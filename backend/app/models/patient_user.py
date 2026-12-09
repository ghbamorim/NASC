from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PatientRelationship(StrEnum):
    """How the user relates to the patient; stored as text and validated in code."""

    SELF = "self"
    CHILD = "child"
    SIBLING = "sibling"
    GRANDCHILD = "grandchild"
    NEPHEW_NIECE = "nephew_niece"
    WARD = "ward"


SELF_ONLY = text("relationship = 'self'")


class PatientUser(Base):
    __tablename__ = "patient_users"
    __table_args__ = (
        # A user is at most one patient, and a patient is at most one user.
        Index(
            "uq_patient_users_self_user",
            "user_id",
            unique=True,
            postgresql_where=SELF_ONLY,
            sqlite_where=SELF_ONLY,
        ),
        Index(
            "uq_patient_users_self_patient",
            "patient_id",
            unique=True,
            postgresql_where=SELF_ONLY,
            sqlite_where=SELF_ONLY,
        ),
    )

    patient_id: Mapped[UUID] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    relationship: Mapped[str] = mapped_column(String(20))
