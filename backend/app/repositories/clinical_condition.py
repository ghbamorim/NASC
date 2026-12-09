from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.load_from_pydantic import LoadFromPydantic
from app.models.clinical_condition import ClinicalCondition
from app.models.patient_condition import PatientCondition
from app.schemas.clinical_condition import (
    ClinicalConditionCreate,
    ClinicalConditionPatch,
    ClinicalConditionUpdate,
)


class ClinicalConditionRepository(LoadFromPydantic):
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, data: ClinicalConditionCreate) -> ClinicalCondition:
        condition = ClinicalCondition(**data.model_dump())
        self.db.add(condition)
        await self.db.flush()
        return condition

    async def get(self, condition_id: UUID) -> ClinicalCondition | None:
        return await self.db.get(ClinicalCondition, condition_id)

    async def get_by_code(self, system: str, code: str) -> ClinicalCondition | None:
        stmt = select(ClinicalCondition).where(
            ClinicalCondition.system == system, ClinicalCondition.code == code
        )
        return await self.db.scalar(stmt)

    async def get_all(self) -> list[ClinicalCondition]:
        stmt = select(ClinicalCondition).order_by(
            ClinicalCondition.system, ClinicalCondition.code
        )
        return list((await self.db.scalars(stmt)).all())

    async def update(
        self,
        condition: ClinicalCondition,
        data: ClinicalConditionUpdate | ClinicalConditionPatch,
    ) -> ClinicalCondition:
        is_patch = isinstance(data, ClinicalConditionPatch)
        self.load_from_pydantic(condition, data, exclude_unset=is_patch)
        await self.db.flush()
        return condition

    async def is_used(self, condition_id: UUID) -> bool:
        stmt = select(func.count()).where(PatientCondition.condition_id == condition_id)
        return bool(await self.db.scalar(stmt))

    async def delete(self, condition: ClinicalCondition) -> None:
        await self.db.delete(condition)
