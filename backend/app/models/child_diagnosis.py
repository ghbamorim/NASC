from datetime import date
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Date, Enum, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SupportLevel(StrEnum):
    LEVEL_1 = "level_1"
    LEVEL_2 = "level_2"
    LEVEL_3 = "level_3"


class DiagnosisSource(StrEnum):
    CAREGIVER_REPORT = "caregiver_report"
    PROFESSIONAL_ASSESSMENT = "professional_assessment"


class DiagnosisStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    DISCARDED = "discarded"


class ChildDiagnosis(Base):
    __tablename__ = "child_diagnoses"

    __table_args__ = (
        Index(
            "uq_child_diagnoses_active",
            "child_id",
            "condition_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    child_id: Mapped[UUID] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"),
        index=True,
    )

    condition_id: Mapped[UUID] = mapped_column(
        ForeignKey("clinical_conditions.id", ondelete="RESTRICT"),
    )

    support_level: Mapped[SupportLevel | None] = mapped_column(
        Enum(SupportLevel),
    )

    diagnosed_at: Mapped[date | None] = mapped_column(Date)

    reported_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
    )

    source: Mapped[DiagnosisSource] = mapped_column(
        Enum(DiagnosisSource),
    )

    status: Mapped[DiagnosisStatus] = mapped_column(
        Enum(DiagnosisStatus),
        default=DiagnosisStatus.ACTIVE,
    )

    supersedes_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("child_diagnoses.id"),
        unique=True,
    )
