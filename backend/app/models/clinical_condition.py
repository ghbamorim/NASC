from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ConditionCategory(Base):
    __tablename__ = "condition_categories"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))


class ClinicalCondition(Base):
    """One code of one classification system (CID-10, CID-11...).

    The same condition in another system, or another code of it, is another row.
    The code system is stored as text and validated in code.
    """

    __tablename__ = "clinical_conditions"
    __table_args__ = (UniqueConstraint("system", "code"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    system: Mapped[str] = mapped_column(String(20))
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(255))
    abbreviation: Mapped[str | None] = mapped_column(String(20))
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("condition_categories.id", ondelete="RESTRICT"), index=True
    )
    # Reference text written for the language model, not for people.
    guidance: Mapped[str | None] = mapped_column(Text)
    guidance_source: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
