import logging
from typing import Any

from app.pipeline.checks import (
    check_draft,
    check_interpretation,
    render_message,
    require_child_evidence,
)
from app.pipeline.context import PipelineContext, PipelineResult
from app.pipeline.contracts import ChildReference, Interpretation, ReviewDecision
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

    Any rejection feeds the next attempt; nothing is sent without full approval.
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
                interpretation = await self.interpreter.interpret(context, attempts)
                issues = check_interpretation(interpretation, context.children)
                if not issues:
                    interpretation = require_child_evidence(interpretation, context)
                    interpretation = self._registry_order(interpretation, context)
                if issues:
                    self._reject(
                        attempts, number, "interpretation", issues, interpretation
                    )
                    interpretation = None
                    continue

            draft = await self.responder.respond(context, interpretation, attempts)
            issues = check_draft(draft, interpretation, context.children)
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

            message = render_message(draft, interpretation, context.children)
            review = await self.judge.review(context, interpretation, message)
            logger.info(
                "PIPELINE_REVIEW attempt=%d decision=%s", number, review.decision
            )
            if review.decision == ReviewDecision.APPROVE:
                return self._result(
                    context, interpretation, draft.mentioned_child_refs, message
                )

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
    def _registry_order(
        interpretation: Interpretation, context: PipelineContext
    ) -> Interpretation:
        """Clarification options always follow registry order, not model order."""
        selected = set(interpretation.child_refs)
        ordered = [ref for ref in context.children.refs if ref in selected]
        return interpretation.model_copy(update={"child_refs": ordered})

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
        mentioned_refs: list[str],
        message: str,
    ) -> PipelineResult:
        ids = context.children.ids
        presented = (
            interpretation.child_refs
            if interpretation.child_reference == ChildReference.AMBIGUOUS
            else []
        )
        return PipelineResult(
            message=message,
            approved=True,
            mentioned_child_ids=[ids[ref] for ref in mentioned_refs],
            presented_child_ids=[ids[ref] for ref in presented],
        )
