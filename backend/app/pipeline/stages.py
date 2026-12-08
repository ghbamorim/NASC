"""LLM-backed pipeline stages. Each stage receives a JSON payload built by code."""

import json
import logging
from typing import Any, Protocol

from pydantic_ai.agent import AgentRunResult

from app.agents.interpreter import interpreter_agent
from app.agents.judge import judge_agent
from app.agents.responder import responder_agent
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import (
    ChildReference,
    DraftResponse,
    Interpretation,
    Review,
    interpretation_type,
)

logger = logging.getLogger(__name__)


class InterpreterStage(Protocol):
    async def interpret(
        self, context: PipelineContext, prior_attempts: list[dict[str, Any]]
    ) -> Interpretation: ...


class ResponderStage(Protocol):
    async def respond(
        self,
        context: PipelineContext,
        interpretation: Interpretation,
        prior_attempts: list[dict[str, Any]],
    ) -> DraftResponse: ...


class JudgeStage(Protocol):
    async def review(
        self, context: PipelineContext, interpretation: Interpretation, message: str
    ) -> Review: ...


def build_payload(
    context: PipelineContext, include_children: bool = True, **fields: Any
) -> str:
    payload = {
        "original_message": context.message,
        "registered_children": [
            record.model_dump(mode="json") for record in context.children.records
        ]
        if include_children
        else "withheld: ask which child she means without naming any",
        "pending_clarification": [
            {"option": number, "ref": ref}
            for number, ref in enumerate(context.pending_refs, start=1)
        ]
        or None,
        **fields,
    }
    message = json.dumps(payload, ensure_ascii=False)
    logger.debug("PIPELINE_PAYLOAD %s", message)
    return message


def log_model(stage: str, result: AgentRunResult[Any]) -> None:
    """Record which model of the fallback list actually answered."""
    logger.info("PIPELINE_MODEL stage=%s model=%s", stage, result.response.model_name)


class LLMInterpreter:
    async def interpret(
        self, context: PipelineContext, prior_attempts: list[dict[str, Any]]
    ) -> Interpretation:
        result = await interpreter_agent.run(
            build_payload(context, prior_attempts=prior_attempts),
            message_history=context.history,
            output_type=interpretation_type(context.children.refs),
        )
        log_model("interpreter", result)
        return Interpretation.model_validate(result.output.model_dump())


class LLMResponder:
    async def respond(
        self,
        context: PipelineContext,
        interpretation: Interpretation,
        prior_attempts: list[dict[str, Any]],
    ) -> DraftResponse:
        if interpretation.child_reference == ChildReference.AMBIGUOUS:
            # Clarifications must not name candidates: the model never sees them.
            payload = build_payload(
                context,
                include_children=False,
                interpretation={
                    "intent": interpretation.intent,
                    "child_reference": interpretation.child_reference,
                    "candidate_count": len(interpretation.child_refs),
                },
                prior_attempts=[
                    {"issues": [context.children.redact(i) for i in attempt["issues"]]}
                    for attempt in prior_attempts
                ],
            )
        else:
            payload = build_payload(
                context,
                interpretation=interpretation.model_dump(mode="json"),
                prior_attempts=prior_attempts,
            )
        result = await responder_agent.run(payload, message_history=context.history)
        log_model("responder", result)
        return result.output


class LLMJudge:
    async def review(
        self, context: PipelineContext, interpretation: Interpretation, message: str
    ) -> Review:
        result = await judge_agent.run(
            build_payload(
                context,
                interpretation=interpretation.model_dump(mode="json"),
                final_message=message,
            ),
            message_history=context.history,
        )
        log_model("judge", result)
        return result.output
