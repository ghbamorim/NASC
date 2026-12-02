from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.models.child_diagnosis import DiagnosisSource, SupportLevel


class ChildReferenceType(StrEnum):
    EXPLICIT = "explicit"
    IMPLICIT = "implicit"
    AMBIGUOUS = "ambiguous"
    NONE = "none"


class ClinicalIntent(StrEnum):
    NONE = "none"
    QUERY = "query"
    CREATE = "create"
    REVISE = "revise"
    DISCARD = "discard"
    CORRECT_PROPOSAL = "correct_proposal"


class ClinicalInformation(BaseModel):
    intent: ClinicalIntent = ClinicalIntent.NONE
    condition_reference: str | None = Field(default=None, min_length=1)
    support_level: SupportLevel | None = None
    diagnosed_at: date | None = None
    source: DiagnosisSource | None = None

    model_config = ConfigDict(extra="forbid")


class ChildResolution(BaseModel):
    reference_type: ChildReferenceType
    reference: str | None = Field(default=None, min_length=1)
    clinical_information: ClinicalInformation = Field(
        default_factory=ClinicalInformation,
    )

    model_config = ConfigDict(extra="forbid")
