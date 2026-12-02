from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PendingActionType(StrEnum):
    CREATE_DIAGNOSIS = "create_diagnosis"
    REVISE_DIAGNOSIS = "revise_diagnosis"
    DISCARD_DIAGNOSIS = "discard_diagnosis"


class PendingActionStatus(StrEnum):
    PENDING = "pending"
    EXECUTED = "executed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class PendingAction(Base):
    __tablename__ = "pending_actions"

    __table_args__ = (
        Index(
            "uq_pending_actions_user_conversation",
            "user_id",
            "conversation_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )

    child_id: Mapped[UUID] = mapped_column(
        ForeignKey("children.id", ondelete="CASCADE"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
    )

    action: Mapped[PendingActionType] = mapped_column(
        Enum(PendingActionType),
    )

    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)

    status: Mapped[PendingActionStatus] = mapped_column(
        Enum(PendingActionStatus),
        default=PendingActionStatus.PENDING,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
    )
