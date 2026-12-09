from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.clinical_condition import ClinicalCondition
from app.models.user import User


class ChildCondition(Base):
    """A clinical condition associated with a child; created_at records when."""

    __tablename__ = "child_conditions"

    child_id: Mapped[UUID] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"),
        primary_key=True,
    )
    condition_id: Mapped[UUID] = mapped_column(
        ForeignKey("clinical_conditions.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )
    # Who made the association; kept as NULL if that user is later deleted.
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )

    condition: Mapped[ClinicalCondition] = relationship(lazy="joined")
    created_by: Mapped[User | None] = relationship(lazy="joined")
