from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clinical_condition import ClinicalCondition
from app.schemas.clinical_condition import ClinicalConditionCreate


class ClinicalConditionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, data: ClinicalConditionCreate) -> ClinicalCondition:
        condition = ClinicalCondition(**data.model_dump())

        self.db.add(condition)
        await self.db.flush()

        return condition

    async def get(self, condition_id: UUID) -> ClinicalCondition | None:
        return await self.db.get(ClinicalCondition, condition_id)

    async def get_by_code(self, code: str) -> ClinicalCondition | None:
        stmt = select(ClinicalCondition).where(ClinicalCondition.code == code)
        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_all(self) -> list[ClinicalCondition]:
        stmt = select(ClinicalCondition).order_by(ClinicalCondition.name)
        result = await self.db.execute(stmt)

        return list(result.scalars().all())
