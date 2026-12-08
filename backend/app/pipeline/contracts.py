"""Generic stage contracts. Capabilities extend the interpretation and the draft with
their own fields for each turn; the core only knows reasoning, intent and message."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator

CORE_INTENTS = ("caregiver_support", "out_of_scope")


class Interpretation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reasoning: str = Field(min_length=1)
    intent: str


class DraftResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1)


def interpretation_type(
    intents: list[str], fields: dict[str, Any]
) -> type[Interpretation]:
    """Interpretation for one turn: allowed intents plus capability fields."""
    intent_type: Any = Literal[tuple(intents)]  # type: ignore[valid-type]
    return create_model(
        "Interpretation",
        __base__=Interpretation,
        intent=(intent_type, ...),
        **fields,
    )


def draft_type(fields: dict[str, Any]) -> type[DraftResponse]:
    """Draft for one turn: the message plus capability fields."""
    if not fields:
        return DraftResponse
    return create_model("DraftResponse", __base__=DraftResponse, **fields)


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
