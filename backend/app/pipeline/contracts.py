from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.agents.tool_registry import AgentTool


class MessageClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: str
    context: str
    tools: list[AgentTool]


class ReviewDecision(StrEnum):
    APPROVE = "approve"
    RETRY_CLASSIFICATION = "retry_classification"
    RETRY_RESPONSE = "retry_response"


class ResponseReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: ReviewDecision
    issues: list[str] = Field(default_factory=list)
    feedback: str = ""


class EvidenceAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    criterion: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    verdict: Literal["pass", "fail", "not_applicable"]


class SemanticReview(ResponseReview):
    assessments: list[EvidenceAssessment] = Field(min_length=1)
    justification: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_decision(self):
        if self.decision == ReviewDecision.APPROVE and (
            self.issues or any(item.verdict == "fail" for item in self.assessments)
        ):
            raise ValueError("Approval cannot contain unresolved objections")
        return self


class FactualReview(SemanticReview):
    requested_reference: str
    first_lookup_result: str
    user_clarification: str
    conclusion_supported: bool

    @model_validator(mode="after")
    def validate_conclusion(self):
        if self.decision == ReviewDecision.APPROVE and not self.conclusion_supported:
            raise ValueError("Approval requires a supported conclusion")
        return self
