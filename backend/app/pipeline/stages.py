"""LLM-backed pipeline stages. Each stage receives a JSON payload built by code."""

import json
import logging
from typing import Any, Protocol

from pydantic_ai.agent import AgentRunResult

from app.agents.interpreter import interpreter_agent
from app.agents.judge import judge_agent
from app.agents.responder import responder_agent
from app.pipeline.capability import Stage
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import (
    CORE_INTENTS,
    DraftResponse,
    Interpretation,
    Review,
    draft_type,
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


def turn_interpretation_type(context: PipelineContext) -> type[Interpretation]:
    intents: list[str] = list(CORE_INTENTS)
    fields: dict[str, Any] = {}
    for turn in context.turns:
        intents += turn.intents
        fields |= turn.interpretation_fields()
    return interpretation_type(intents, fields)


def turn_draft_type(context: PipelineContext) -> type[DraftResponse]:
    fields: dict[str, Any] = {}
    for turn in context.turns:
        fields |= turn.draft_fields()
    return draft_type(fields)


def build_payload(
    context: PipelineContext,
    stage: Stage,
    interpretation: Interpretation | None = None,
    **fields: Any,
) -> str:
    payload: dict[str, Any] = {"original_message": context.message, **fields}
    if interpretation is not None:
        payload["interpretation"] = interpretation.model_dump(mode="json")
    for turn in context.turns:
        turn.payload(stage, payload, interpretation)
    message = json.dumps(payload, ensure_ascii=False)
    logger.debug("PIPELINE_PAYLOAD stage=%s %s", stage, message)
    return message


def log_model(stage: Stage, result: AgentRunResult[Any]) -> None:
    """Record which model of the fallback list actually answered."""
    logger.info("PIPELINE_MODEL stage=%s model=%s", stage, result.response.model_name)


class LLMInterpreter:
    async def interpret(
        self, context: PipelineContext, prior_attempts: list[dict[str, Any]]
    ) -> Interpretation:
        result = await interpreter_agent.run(
            build_payload(context, "interpreter", prior_attempts=prior_attempts),
            message_history=context.history,
            output_type=turn_interpretation_type(context),
        )
        log_model("interpreter", result)
        return result.output


class LLMResponder:
    async def respond(
        self,
        context: PipelineContext,
        interpretation: Interpretation,
        prior_attempts: list[dict[str, Any]],
    ) -> DraftResponse:
        result = await responder_agent.run(
            build_payload(
                context, "responder", interpretation, prior_attempts=prior_attempts
            ),
            message_history=context.history,
            output_type=turn_draft_type(context),
        )
        log_model("responder", result)
        return result.output


class LLMJudge:
    async def review(
        self, context: PipelineContext, interpretation: Interpretation, message: str
    ) -> Review:
        result = await judge_agent.run(
            build_payload(context, "judge", interpretation, final_message=message),
            message_history=context.history,
        )
        log_model("judge", result)
        return result.output
