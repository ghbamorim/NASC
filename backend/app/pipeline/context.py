from dataclasses import dataclass, field

from pydantic import BaseModel, Field, SerializeAsAny
from pydantic_ai.messages import ModelMessage

from app.agents.dependencies import AgentDependencies
from app.pipeline.contracts import MessageClassification, ResponseReview
from app.schemas.agent_response import AgentResponse


class ValidatorReview(BaseModel):
    validator: str
    review: SerializeAsAny[ResponseReview]


class PipelineAttempt(BaseModel):
    number: int
    classification: MessageClassification
    response: AgentResponse
    execution_trace: list[ModelMessage]
    reviews: list[ValidatorReview] = Field(default_factory=list)


@dataclass
class PipelineContext:
    message: str
    history: list[ModelMessage]
    deps: AgentDependencies
    classification: MessageClassification | None = None
    response: AgentResponse | None = None
    execution_trace: list[ModelMessage] = field(default_factory=list)
    attempts: list[PipelineAttempt] = field(default_factory=list)
