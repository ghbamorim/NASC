from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.child_condition import ChildCondition
from app.models.clinical_condition import ClinicalCondition


class ChildConditionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(
        self, child_id: UUID, condition_id: UUID, created_by_user_id: UUID | None
    ) -> ChildCondition:
        child_condition = ChildCondition(
            child_id=child_id,
            condition_id=condition_id,
            created_by_user_id=created_by_user_id,
        )
        self.db.add(child_condition)
        await self.db.flush()
        # Loads created_at and the related condition and user.
        await self.db.refresh(child_condition)
        return child_condition

    async def get(self, child_id: UUID, condition_id: UUID) -> ChildCondition | None:
        return await self.db.get(ChildCondition, (child_id, condition_id))

    async def get_by_child(self, child_id: UUID) -> list[ChildCondition]:
        stmt = (
            select(ChildCondition)
            .join(ChildCondition.condition)
            .where(ChildCondition.child_id == child_id)
            .order_by(ClinicalCondition.system, ClinicalCondition.code)
        )
        return list((await self.db.scalars(stmt)).all())

    async def delete(self, child_condition: ChildCondition) -> None:
        await self.db.delete(child_condition)
        await self.db.flush()
