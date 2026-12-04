import asyncio
import logging

from app.pipeline.context import PipelineAttempt, PipelineContext, ValidatorReview
from app.pipeline.contracts import ReviewDecision
from app.pipeline.stages import (
    ClassificationStage,
    ClinicalValidator,
    ExecutionStage,
    FactualValidator,
    PipelineStage,
    PipelineValidator,
    SecurityValidator,
)
from app.pipeline.validators import ToolUsageValidator
from app.schemas.agent_response import AgentResponse

logger = logging.getLogger(__name__)


class ChatPipeline:
    def __init__(
        self,
        classification: PipelineStage | None = None,
        execution: PipelineStage | None = None,
        validators: list[PipelineValidator] | None = None,
        max_attempts: int = 3,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.classification = classification or ClassificationStage()
        self.execution = execution or ExecutionStage()
        self.validators = (
            validators
            if validators is not None
            else [
                ToolUsageValidator(),
                FactualValidator(),
                SecurityValidator(),
                ClinicalValidator(),
            ]
        )
        self.max_attempts = max_attempts

    async def run(self, context: PipelineContext) -> AgentResponse:
        reclassify = True
        for attempt in range(1, self.max_attempts + 1):
            if reclassify:
                await self.classification.execute(context)
            await self.execution.execute(context)
            if context.classification is None or context.response is None:
                raise RuntimeError("Pipeline produced no classification or response")
            snapshot = PipelineAttempt(
                number=attempt,
                classification=context.classification,
                response=context.response,
                execution_trace=context.execution_trace,
            ).model_copy(deep=True)
            reviews = await asyncio.gather(
                *(validator.validate(context) for validator in self.validators)
            )
            for validator, review in zip(self.validators, reviews, strict=True):
                logger.info(
                    "PIPELINE_REVIEW attempt=%d validator=%s decision=%s",
                    attempt,
                    type(validator).__name__,
                    review.decision,
                )
                snapshot.reviews.append(
                    ValidatorReview(
                        validator=type(validator).__name__, review=review
                    ).model_copy(deep=True)
                )
            context.attempts.append(snapshot)
            if all(review.decision == ReviewDecision.APPROVE for review in reviews):
                return context.response
            reclassify = any(
                review.decision == ReviewDecision.RETRY_CLASSIFICATION
                for review in reviews
            )
        return AgentResponse(
            message="Não consegui gerar uma resposta confiável neste momento. Por favor, tente novamente.",
        )
