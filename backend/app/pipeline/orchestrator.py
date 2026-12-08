import logging
from typing import Any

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
    """interpret (LLM) -> check (code) -> respond (LLM) -> check (code) -> judge (LLM).

    Capability rules run through the hooks of context.turns. Any rejection feeds the
    next attempt; nothing is sent without full approval.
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
        turns = context.turns

        for number in range(1, self.max_attempts + 1):
            if interpretation is None:
                interpretation = await self.interpreter.interpret(context, attempts)
                issues = [
                    i for t in turns for i in t.check_interpretation(interpretation)
                ]
                if issues:
                    self._reject(
                        attempts, number, "interpretation", issues, interpretation
                    )
                    interpretation = None
                    continue
                for turn in turns:
                    interpretation = turn.refine(interpretation, context)

            draft = await self.responder.respond(context, interpretation, attempts)
            issues = check_identifiers(draft.message) + [
                i for t in turns for i in t.check_draft(draft, interpretation)
            ]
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

            message = draft.message
            for turn in turns:
                message = turn.render(message, interpretation)
            review = await self.judge.review(context, interpretation, message)
            logger.info(
                "PIPELINE_REVIEW attempt=%d decision=%s", number, review.decision
            )
            if review.decision == ReviewDecision.APPROVE:
                return self._result(context, interpretation, draft, message)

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
        context: PipelineContext,
        interpretation: Interpretation,
        draft: DraftResponse,
        message: str,
    ) -> PipelineResult:
        state = {
            turn.name: turn_state
            for turn in context.turns
            if (turn_state := turn.state(interpretation, draft)) is not None
        }
        response_type = next(
            (
                kind
                for turn in context.turns
                if (kind := turn.response_type(interpretation, draft)) is not None
            ),
            "general",
        )
        return PipelineResult(
            message=message,
            approved=True,
            state=state,
            response_type=response_type,
        )
