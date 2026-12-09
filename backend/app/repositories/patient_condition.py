from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clinical_condition import ClinicalCondition
from app.models.patient_condition import PatientCondition


class PatientConditionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(
        self, patient_id: UUID, condition_id: UUID, created_by_user_id: UUID | None
    ) -> PatientCondition:
        patient_condition = PatientCondition(
            patient_id=patient_id,
            condition_id=condition_id,
            created_by_user_id=created_by_user_id,
        )
        self.db.add(patient_condition)
        await self.db.flush()
        # Loads created_at and the related condition and user.
        await self.db.refresh(patient_condition)
        return patient_condition

    async def get(
        self, patient_id: UUID, condition_id: UUID
    ) -> PatientCondition | None:
        return await self.db.get(PatientCondition, (patient_id, condition_id))

    async def get_by_patient(self, patient_id: UUID) -> list[PatientCondition]:
        stmt = (
            select(PatientCondition)
            .join(PatientCondition.condition)
            .where(PatientCondition.patient_id == patient_id)
            .order_by(ClinicalCondition.system, ClinicalCondition.code)
        )
        return list((await self.db.scalars(stmt)).all())

    async def delete(self, patient_condition: PatientCondition) -> None:
        await self.db.delete(patient_condition)
        await self.db.flush()
