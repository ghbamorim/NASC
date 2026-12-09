from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patient import Patient
from app.models.patient_user import PatientUser
from app.models.user import User


class PatientUserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, patient_id: UUID, user_id: UUID) -> PatientUser:
        patient_user = PatientUser(
            patient_id=patient_id,
            user_id=user_id,
        )

        self.db.add(patient_user)
        await self.db.flush()

        return patient_user

    async def get(self, patient_id: UUID, user_id: UUID) -> PatientUser | None:
        return await self.db.get(PatientUser, (patient_id, user_id))

    async def get_users_by_patient(self, patient_id: UUID) -> list[User]:
        stmt = (
            select(User)
            .join(PatientUser, PatientUser.user_id == User.id)
            .where(PatientUser.patient_id == patient_id)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_patients_by_user(self, user_id: UUID) -> list[Patient]:
        stmt = (
            select(Patient)
            .join(PatientUser, PatientUser.patient_id == Patient.id)
            .where(PatientUser.user_id == user_id)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def delete(self, patient_user: PatientUser) -> None:
        await self.db.delete(patient_user)
        await self.db.flush()
