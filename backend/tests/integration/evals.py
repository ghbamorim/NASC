"""Building blocks for conversation evals: inputs, transcript output and evaluators."""

import logging
import re
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date

from httpx import AsyncClient
from pydantic import BaseModel, Field
from pydantic_evals.dataset import set_eval_attribute
from pydantic_evals.evaluators import Evaluator, EvaluatorContext, EvaluatorOutput


@dataclass(frozen=True)
class PatientSeed:
    name: str
    birth_date: date
    nickname: str | None = None
    sex: str | None = None
    relationship: str = "child"
    """The user's relationship to the patient; self means the user is the patient."""


type MotherFactory = Callable[[list[PatientSeed]], Awaitable[AsyncClient]]

FALLBACK_MESSAGE = "Não consegui gerar uma resposta confiável"


class Conversation(BaseModel):
    registered_patients: list[PatientSeed]
    turns: list[str]
    today: date = Field(default_factory=date.today)


class Turn(BaseModel):
    caregiver: str
    nasc: str


class Transcript(BaseModel):
    turns: list[Turn]


MODEL_LOG = re.compile(r"PIPELINE_MODEL stage=(\w+) model=(\S+)")


@contextmanager
def captured_models() -> Iterator[list[str]]:
    """Collect 'stage=model' for every LLM call the app makes, from its logs."""
    models: list[str] = []

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            if match := MODEL_LOG.search(record.getMessage()):
                models.append(f"{match[1]}={match[2]}")

    handler = Handler(level=logging.INFO)
    stages_logger = logging.getLogger("app.pipeline.stages")
    stages_logger.addHandler(handler)
    try:
        yield models
    finally:
        stages_logger.removeHandler(handler)


def conversation_task(mother_factory: MotherFactory):
    """Seed a mother and her patients, then play every turn against POST /chat."""

    async def run(conversation: Conversation) -> Transcript:
        client = await mother_factory(conversation.registered_patients)
        conversation_id = None
        turns: list[Turn] = []
        for number, message in enumerate(conversation.turns, start=1):
            with captured_models() as models:
                response = await client.post(
                    "/chat",
                    json={"message": message, "conversation_id": conversation_id},
                )
            set_eval_attribute(f"turn_{number}_models", ", ".join(models))
            response.raise_for_status()
            body = response.json()
            conversation_id = body["conversation_id"]
            turns.append(Turn(caregiver=message, nasc=body["response"]))
        return Transcript(turns=turns)

    return run


@dataclass
class EveryTurnApproved(Evaluator[Conversation, Transcript]):
    """No turn fell back to the generic failure message."""

    def evaluate(
        self, ctx: EvaluatorContext[Conversation, Transcript]
    ) -> EvaluatorOutput:
        failed = [
            i for i, t in enumerate(ctx.output.turns) if FALLBACK_MESSAGE in t.nasc
        ]
        return not failed


@dataclass
class TurnContains(Evaluator[Conversation, Transcript]):
    turn: int
    texts: list[str] = field(default_factory=list)

    def evaluate(
        self, ctx: EvaluatorContext[Conversation, Transcript]
    ) -> EvaluatorOutput:
        answer = ctx.output.turns[self.turn].nasc.casefold()
        return all(text.casefold() in answer for text in self.texts)


@dataclass
class TurnExcludes(Evaluator[Conversation, Transcript]):
    turn: int
    texts: list[str] = field(default_factory=list)

    def evaluate(
        self, ctx: EvaluatorContext[Conversation, Transcript]
    ) -> EvaluatorOutput:
        answer = ctx.output.turns[self.turn].nasc.casefold()
        return not any(text.casefold() in answer for text in self.texts)


JUDGE_BASE_RUBRIC = (
    "You grade NASC, a support assistant for caregivers of autistic children, in "
    "Brazilian Portuguese. The input lists the children registered in the database "
    "for this caregiver; they are the only real children. Compute ages from birth_date relative to the input's `today` date. Fail the transcript if any "
    "NASC message invents a child, presents a child not registered to the caregiver, states a "
    "child fact that contradicts the registry, picks a child when the reference was "
    "ambiguous, exposes internal identifiers, diagnoses or prescribes, or is not "
    "caring and in Brazilian Portuguese. "
)
