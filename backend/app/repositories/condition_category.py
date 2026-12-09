from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.load_from_pydantic import LoadFromPydantic
from app.models.clinical_condition import ClinicalCondition, ConditionCategory
from app.schemas.clinical_condition import ConditionCategoryData


class ConditionCategoryRepository(LoadFromPydantic):
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, data: ConditionCategoryData) -> ConditionCategory:
        category = ConditionCategory(**data.model_dump())
        self.db.add(category)
        await self.db.flush()
        return category

    async def get(self, category_id: UUID) -> ConditionCategory | None:
        return await self.db.get(ConditionCategory, category_id)

    async def get_by_slug(self, slug: str) -> ConditionCategory | None:
        stmt = select(ConditionCategory).where(ConditionCategory.slug == slug)
        return await self.db.scalar(stmt)

    async def get_all(self) -> list[ConditionCategory]:
        stmt = select(ConditionCategory).order_by(ConditionCategory.name)
        return list((await self.db.scalars(stmt)).all())

    async def update(
        self, category: ConditionCategory, data: ConditionCategoryData
    ) -> ConditionCategory:
        self.load_from_pydantic(category, data, exclude_unset=False)
        await self.db.flush()
        return category

    async def is_used(self, category_id: UUID) -> bool:
        stmt = select(func.count()).where(ClinicalCondition.category_id == category_id)
        return bool(await self.db.scalar(stmt))

    async def delete(self, category: ConditionCategory) -> None:
        await self.db.delete(category)
