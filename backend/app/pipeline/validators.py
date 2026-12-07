from app.pipeline.context import PipelineContext
from app.pipeline.contracts import ResponseReview, ReviewDecision


class ToolUsageValidator:
    async def validate(self, context: PipelineContext) -> ResponseReview:
        if context.classification is None or context.response is None:
            raise RuntimeError("Execution required")
        unexpected = set(context.deps.tool_results) - set(context.classification.tools)
        if unexpected:
            return ResponseReview(
                decision=ReviewDecision.RETRY_CLASSIFICATION,
                issues=["Unexpected tools: " + ", ".join(sorted(unexpected))],
            )
        return ResponseReview(decision=ReviewDecision.APPROVE)
