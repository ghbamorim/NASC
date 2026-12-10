import logging
from typing import Any

from app.pipeline.capability import Outcome
from app.pipeline.checks import check_identifiers
from app.pipeline.context import PipelineContext, PipelineResult
from app.pipeline.contracts import DraftResponse, Interpretation, ReviewDecision
from app.pipeline.stages import (
    InterpreterStage,
    JudgeStage,
    LLMInterpreter,
    LLMJudge,
    LLMResponder,
    ResponderStage,
)

logger = logging.getLogger(__name__)

FALLBACK_MESSAGE = (
    "Não consegui gerar uma resposta confiável neste momento. "
    "Por favor, tente novamente."
)


class ChatPipeline:
    """interpret (LLM) -> decide (code) -> respond (LLM) -> check (code) -> finish
    (code) -> judge (LLM).

    Capability rules run through the methods of context.capabilities. Any rejection
    feeds the next attempt; nothing is sent without full approval.
    """

    def __init__(
        self,
        interpreter: InterpreterStage | None = None,
        responder: ResponderStage | None = None,
        judge: JudgeStage | None = None,
        max_attempts: int = 3,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.interpreter = interpreter or LLMInterpreter()
        self.responder = responder or LLMResponder()
        self.judge = judge or LLMJudge()
        self.max_attempts = max_attempts

    async def run(self, context: PipelineContext) -> PipelineResult:
        attempts: list[dict[str, Any]] = []
        interpretation: Interpretation | None = None

        for number in range(1, self.max_attempts + 1):
            if interpretation is None:
                interpretation = await self._interpret(context, attempts, number)
                if interpretation is None:
                    continue

            draft = await self.responder.respond(context, interpretation, attempts)
            issues = self._check(context, draft, interpretation)
            if issues:
                self._reject(
                    attempts,
                    number,
                    "response_check",
                    issues,
                    interpretation,
                    draft.message,
                )
                continue

            message, outcomes = self._finish(context, draft, interpretation)
            review = await self.judge.review(context, interpretation, message)
            logger.info(
                "PIPELINE_REVIEW attempt=%d decision=%s", number, review.decision
            )
            if review.decision == ReviewDecision.APPROVE:
                return self._result(context, outcomes, message)

            self._reject(
                attempts,
                number,
                "review",
                review.issues + ([review.feedback] if review.feedback else []),
                interpretation,
                message,
            )
            if review.decision == ReviewDecision.RETRY_INTERPRETATION:
                interpretation = None

        logger.warning("PIPELINE_EXHAUSTED attempts=%d", self.max_attempts)
        return PipelineResult(message=FALLBACK_MESSAGE, approved=False)

    async def _interpret(
        self, context: PipelineContext, attempts: list[dict[str, Any]], number: int
    ) -> Interpretation | None:
        """Interpret the message and apply every capability's rules to it."""
        interpretation = await self.interpreter.interpret(context, attempts)
        issues: list[str] = []
        for capability in context.capabilities:
            decision = capability.decide(interpretation, context)
            issues += decision.issues
            interpretation = decision.interpretation
        if issues:
            self._reject(attempts, number, "interpretation", issues, interpretation)
            return None
        return interpretation

    @staticmethod
    def _check(
        context: PipelineContext, draft: DraftResponse, interpretation: Interpretation
    ) -> list[str]:
        issues = check_identifiers(draft.message)
        for capability in context.capabilities:
            issues += capability.check(draft, interpretation)
        return issues

    @staticmethod
    def _finish(
        context: PipelineContext, draft: DraftResponse, interpretation: Interpretation
    ) -> tuple[str, list[Outcome]]:
        """Each capability composes on top of the message of the previous one."""
        outcomes: list[Outcome] = []
        message = draft.message
        for capability in context.capabilities:
            outcome = capability.finish(message, draft, interpretation)
            outcomes.append(outcome)
            message = outcome.message
        return message, outcomes

    @staticmethod
    def _reject(
        attempts: list[dict[str, Any]],
        number: int,
        stage: str,
        issues: list[str],
        interpretation: Interpretation,
        message: str | None = None,
    ) -> None:
        logger.info(
            "PIPELINE_REJECTED attempt=%d stage=%s issues=%s", number, stage, issues
        )
        attempts.append(
            {
                "attempt": number,
                "rejected_at": stage,
                "issues": issues,
                "interpretation": interpretation.model_dump(mode="json"),
                "message": message,
            }
        )

    @staticmethod
    def _result(
        context: PipelineContext, outcomes: list[Outcome], message: str
    ) -> PipelineResult:
        state: dict[str, Any] = {}
        response_type = "general"
        for capability, outcome in zip(context.capabilities, outcomes, strict=True):
            if outcome.state is not None:
                state[capability.name] = outcome.state
            if outcome.response_type is not None and response_type == "general":
                response_type = outcome.response_type
        return PipelineResult(
            message=message,
            approved=True,
            state=state,
            response_type=response_type,
        )
