from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.child_diagnosis import (
    DiagnosisSource,
    DiagnosisStatus,
    SupportLevel,
)


class BaseChildDiagnosis(BaseModel):
    support_level: SupportLevel | None = None
    diagnosed_at: date | None = None
    source: DiagnosisSource


class ChildDiagnosisCreate(BaseChildDiagnosis):
    child_id: UUID
    condition_id: UUID


class ChildDiagnosisRevision(BaseChildDiagnosis):
    pass


class ChildDiagnosisPersist(ChildDiagnosisCreate):
    reported_by: UUID
    supersedes_id: UUID | None = None
    status: DiagnosisStatus = DiagnosisStatus.ACTIVE


class ChildDiagnosisResponse(BaseChildDiagnosis):
    id: UUID
    child_id: UUID
    condition_id: UUID
    reported_by: UUID | None
    status: DiagnosisStatus
    supersedes_id: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
