import json
import logging
from typing import Protocol

from pydantic_ai.messages import ModelMessagesTypeAdapter

from app.agents.classifier import classifier_agent
from app.agents.nasc import create_nasc_agent
from app.agents.reviewer import clinical_reviewer, factual_reviewer, security_reviewer
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import ResponseReview

logger = logging.getLogger(__name__)


class PipelineStage(Protocol):
    async def execute(self, context: PipelineContext) -> None: ...


class PipelineValidator(Protocol):
    async def validate(self, context: PipelineContext) -> ResponseReview: ...


def execution_evidence(trace):
    return [
        part
        for message in ModelMessagesTypeAdapter.dump_python(trace, mode="json")
        for part in message["parts"]
        if part["part_kind"] not in ("user-prompt", "system-prompt")
    ]


def deliberation_message(context: PipelineContext, **current) -> str:
    return json.dumps(
        {
            "original_message": context.message,
            "prior_attempts": [
                {
                    **attempt.model_dump(mode="json", exclude={"execution_trace"}),
                    "execution_trace": execution_evidence(attempt.execution_trace),
                    "status": "rejected_inference",
                }
                for attempt in context.attempts
            ],
            **current,
        },
        ensure_ascii=False,
    )


def log_agent_input(
    stage: str, message: str, context: PipelineContext, instructions: str = ""
) -> None:
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(
            "PIPELINE_%s_INPUT %s",
            stage,
            json.dumps(
                {
                    "message": message,
                    "history": ModelMessagesTypeAdapter.dump_python(
                        context.history, mode="json"
                    ),
                    "instructions": instructions,
                },
                ensure_ascii=False,
            ),
        )


class ClassificationStage:
    async def execute(self, context: PipelineContext) -> None:
        message = deliberation_message(context)
        log_agent_input("CLASSIFICATION", message, context)
        result = await classifier_agent.run(
            message,
            message_history=context.history,
        )
        context.classification = result.output
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "PIPELINE_CLASSIFICATION_OUTPUT %s", result.output.model_dump_json()
            )
        logger.info(
            "PIPELINE_CLASSIFICATION tools=%s",
            json.dumps([tool.value for tool in result.output.tools]),
        )


class ExecutionStage:
    async def execute(self, context: PipelineContext) -> None:
        if context.classification is None:
            raise RuntimeError("Classification required")
        context.deps.tool_results.clear()
        context.response = None
        context.execution_trace.clear()
        agent = create_nasc_agent(context.classification.tools)
        message = deliberation_message(
            context, classification=context.classification.model_dump(mode="json")
        )
        log_agent_input("EXECUTION", message, context)
        result = await agent.run(
            message, message_history=context.history, deps=context.deps
        )
        context.response = result.output
        context.execution_trace = result.new_messages()
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "PIPELINE_EXECUTION_OUTPUT %s",
                json.dumps(
                    {
                        "response": result.output.model_dump(mode="json"),
                        "execution_trace": ModelMessagesTypeAdapter.dump_python(
                            context.execution_trace, mode="json"
                        ),
                    },
                    ensure_ascii=False,
                ),
            )


class SemanticValidator:
    reviewer = factual_reviewer

    async def validate(self, context: PipelineContext) -> ResponseReview:
        if context.classification is None or context.response is None:
            raise RuntimeError("Execution required")
        message = deliberation_message(
            context,
            classification=context.classification.model_dump(mode="json"),
            response=context.response.model_dump(mode="json"),
            execution_trace=execution_evidence(context.execution_trace),
        )
        log_agent_input(type(self).__name__.upper(), message, context)
        result = await self.reviewer.run(message, message_history=context.history)
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "PIPELINE_%s_OUTPUT %s",
                type(self).__name__.upper(),
                result.output.model_dump_json(),
            )
        return result.output


class FactualValidator(SemanticValidator):
    reviewer = factual_reviewer


class SecurityValidator(SemanticValidator):
    reviewer = security_reviewer


class ClinicalValidator(SemanticValidator):
    reviewer = clinical_reviewer
