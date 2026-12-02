from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.clinical_condition import ClinicalCondition
from app.repositories.clinical_condition import ClinicalConditionRepository
from app.schemas.clinical_condition import ClinicalConditionCreate


class ClinicalConditionService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        clinical_condition_repository: ClinicalConditionRepository | None = None,
    ) -> None:
        self.clinical_condition_repository = (
            clinical_condition_repository or ClinicalConditionRepository(db)
        )

    async def get_clinical_condition(
        self,
        condition_id: UUID,
    ) -> ClinicalCondition:
        condition = await self.clinical_condition_repository.get(
            condition_id,
        )

        if condition is None:
            raise NotFoundError("Clinical condition")

        return condition

    async def get_clinical_conditions(self) -> list[ClinicalCondition]:
        return await self.clinical_condition_repository.get_all()

    async def create_clinical_condition(
        self,
        data: ClinicalConditionCreate,
    ) -> ClinicalCondition:
        existing = await self.clinical_condition_repository.get_by_code(
            data.code,
        )

        if existing is not None:
            raise ValueError("Clinical condition code already exists")

        return await self.clinical_condition_repository.create(data)
