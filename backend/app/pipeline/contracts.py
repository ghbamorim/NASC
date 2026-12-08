from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator


class Intent(StrEnum):
    CAREGIVER_SUPPORT = "caregiver_support"
    CHILDREN_INFO = "children_info"
    OUT_OF_SCOPE = "out_of_scope"


class ChildReference(StrEnum):
    NONE = "none"
    IDENTIFIED = "identified"
    ALL = "all"
    AMBIGUOUS = "ambiguous"
    NOT_REGISTERED = "not_registered"


class Interpretation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reasoning: str = Field(min_length=1)
    intent: Intent
    child_reference: ChildReference
    child_refs: list[str] = Field(default_factory=list)


def interpretation_type(refs: list[str]) -> type[Interpretation]:
    """Restrict child_refs to the refs registered in this turn."""
    if not refs:
        return Interpretation
    ref_type = Literal[tuple(refs)]  # type: ignore[valid-type]
    return create_model(
        "Interpretation",
        __base__=Interpretation,
        child_refs=(list[ref_type], Field(default_factory=list)),  # type: ignore[valid-type]
    )


class DraftResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1)
    mentioned_child_refs: list[str] = Field(default_factory=list)


class ReviewDecision(StrEnum):
    APPROVE = "approve"
    RETRY_INTERPRETATION = "retry_interpretation"
    RETRY_RESPONSE = "retry_response"


class Assessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    verdict: Literal["pass", "fail", "not_applicable"]


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessments: list[Assessment] = Field(min_length=1)
    issues: list[str] = Field(default_factory=list)
    decision: ReviewDecision
    feedback: str = ""

    @model_validator(mode="after")
    def validate_decision(self):
        failed = any(item.verdict == "fail" for item in self.assessments)
        if self.decision == ReviewDecision.APPROVE and (self.issues or failed):
            raise ValueError("Approval cannot contain failed criteria or issues")
        if self.decision != ReviewDecision.APPROVE and not (self.issues or failed):
            raise ValueError("Rejection requires a failed criterion or an issue")
        return self
