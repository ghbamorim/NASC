from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.conversation import Conversation

type MessageRole = Literal["user", "assistant"]


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "sequence",
            name="uq_messages_conversation_sequence",
        ),
        UniqueConstraint(
            "conversation_id",
            "external_message_id",
            name="uq_messages_conversation_external_id",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    sequence: Mapped[int] = mapped_column(Integer)
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    role: Mapped[MessageRole] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    response_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )
    conversation: Mapped["Conversation"] = relationship(
        back_populates="messages",
        lazy="raise",
    )
    external_message_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    pipeline_state: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    """Per-capability conversation state produced with this reply, by capability name."""
