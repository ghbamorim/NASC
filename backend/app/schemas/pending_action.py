from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.models.pending_action import (
    PendingActionStatus,
    PendingActionType,
)


class PendingActionCreate(BaseModel):
    user_id: UUID
    child_id: UUID
    conversation_id: UUID
    action: PendingActionType
    payload: dict[str, Any]
    expires_at: datetime
    status: PendingActionStatus = PendingActionStatus.PENDING
