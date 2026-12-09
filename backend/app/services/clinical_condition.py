from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.clinical_condition import ClinicalCondition, ConditionCategory
from app.repositories.clinical_condition import ClinicalConditionRepository
from app.repositories.condition_category import ConditionCategoryRepository
from app.schemas.clinical_condition import (
    ClinicalConditionCreate,
    ClinicalConditionPatch,
    ClinicalConditionUpdate,
    ConditionCategoryData,
)


class ClinicalConditionService:
    def __init__(
        self,
        db: AsyncSession,
        repository: ClinicalConditionRepository | None = None,
        category_repository: ConditionCategoryRepository | None = None,
    ) -> None:
        self.repository = repository or ClinicalConditionRepository(db)
        self.category_repository = category_repository or ConditionCategoryRepository(
            db
        )

    # Categories

    async def get_category(self, category_id: UUID) -> ConditionCategory:
        category = await self.category_repository.get(category_id)
        if category is None:
            raise NotFoundError("Condition category")
        return category

    async def get_categories(self) -> list[ConditionCategory]:
        return await self.category_repository.get_all()

    async def _check_category_slug(self, category_id: UUID | None, slug: str) -> None:
        existing = await self.category_repository.get_by_slug(slug)
        if existing is not None and existing.id != category_id:
            raise ConflictError("A condition category with this slug already exists")

    async def create_category(self, data: ConditionCategoryData) -> ConditionCategory:
        await self._check_category_slug(None, data.slug)
        return await self.category_repository.create(data)

    async def update_category(
        self, category_id: UUID, data: ConditionCategoryData
    ) -> ConditionCategory:
        category = await self.get_category(category_id)
        await self._check_category_slug(category_id, data.slug)
        return await self.category_repository.update(category, data)

    async def delete_category(self, category_id: UUID) -> None:
        category = await self.get_category(category_id)
        if await self.category_repository.is_used(category_id):
            raise ConflictError("The category is used by clinical conditions")
        await self.category_repository.delete(category)

    # Conditions

    async def get_condition(self, condition_id: UUID) -> ClinicalCondition:
        condition = await self.repository.get(condition_id)
        if condition is None:
            raise NotFoundError("Clinical condition")
        return condition

    async def get_conditions(self) -> list[ClinicalCondition]:
        return await self.repository.get_all()

    async def _check_condition(
        self,
        condition_id: UUID | None,
        system: str,
        code: str,
        category_id: UUID | None,
    ) -> None:
        if category_id is not None:
            await self.get_category(category_id)

        existing = await self.repository.get_by_code(system, code)
        if existing is not None and existing.id != condition_id:
            raise ConflictError(f"{system} {code} is already registered")

    async def create_condition(
        self, data: ClinicalConditionCreate
    ) -> ClinicalCondition:
        await self._check_condition(None, data.system, data.code, data.category_id)
        return await self.repository.create(data)

    async def update_condition(
        self,
        condition_id: UUID,
        data: ClinicalConditionUpdate | ClinicalConditionPatch,
    ) -> ClinicalCondition:
        condition = await self.get_condition(condition_id)
        await self._check_condition(
            condition_id,
            data.system or condition.system,
            data.code or condition.code,
            data.category_id,
        )
        return await self.repository.update(condition, data)

    async def delete_condition(self, condition_id: UUID) -> None:
        condition = await self.get_condition(condition_id)
        if await self.repository.is_used(condition_id):
            raise ConflictError("The clinical condition is associated with patients")
        await self.repository.delete(condition)
