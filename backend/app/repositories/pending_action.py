from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pending_action import PendingAction, PendingActionStatus
from app.schemas.pending_action import PendingActionCreate


class PendingActionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, data: PendingActionCreate) -> PendingAction:
        action = PendingAction(**data.model_dump())

        self.db.add(action)
        await self.db.flush()

        return action

    async def get(self, action_id: UUID) -> PendingAction | None:
        return await self.db.get(PendingAction, action_id)

    async def get_pending(
        self,
        user_id: UUID,
        conversation_id: UUID,
    ) -> PendingAction | None:
        stmt = select(PendingAction).where(
            PendingAction.user_id == user_id,
            PendingAction.conversation_id == conversation_id,
            PendingAction.status == PendingActionStatus.PENDING,
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def update_status(
        self,
        action: PendingAction,
        status: PendingActionStatus,
    ) -> PendingAction | None:
        stmt = (
            update(PendingAction)
            .where(
                PendingAction.id == action.id,
                PendingAction.status == PendingActionStatus.PENDING,
            )
            .values(status=status)
            .returning(PendingAction)
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def consume(
        self,
        action_id: UUID,
        user_id: UUID,
        conversation_id: UUID,
        now: datetime,
    ) -> PendingAction | None:
        stmt = (
            update(PendingAction)
            .where(
                PendingAction.id == action_id,
                PendingAction.user_id == user_id,
                PendingAction.conversation_id == conversation_id,
                PendingAction.status == PendingActionStatus.PENDING,
                PendingAction.expires_at > now,
            )
            .values(status=PendingActionStatus.EXECUTED)
            .returning(PendingAction)
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()
