from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patient import Patient
from app.models.patient_user import PatientRelationship, PatientUser
from app.models.user import User


class PatientUserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(
        self, patient_id: UUID, user_id: UUID, relationship: str
    ) -> PatientUser:
        patient_user = PatientUser(
            patient_id=patient_id,
            user_id=user_id,
            relationship=relationship,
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

    async def get_self_links(
        self, patient_id: UUID, user_id: UUID
    ) -> list[PatientUser]:
        """Self links of the patient or of the user."""
        stmt = select(PatientUser).where(
            PatientUser.relationship == PatientRelationship.SELF,
            or_(PatientUser.patient_id == patient_id, PatientUser.user_id == user_id),
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_user_links(self, patient_id: UUID) -> list[tuple[User, str]]:
        stmt = (
            select(User, PatientUser.relationship)
            .join(PatientUser, PatientUser.user_id == User.id)
            .where(PatientUser.patient_id == patient_id)
        )

        result = await self.db.execute(stmt)
        return [(user, relationship) for user, relationship in result.all()]

    async def get_patient_links(self, user_id: UUID) -> list[tuple[Patient, str]]:
        stmt = (
            select(Patient, PatientUser.relationship)
            .join(PatientUser, PatientUser.patient_id == Patient.id)
            .where(PatientUser.user_id == user_id)
        )

        result = await self.db.execute(stmt)
        return [(patient, relationship) for patient, relationship in result.all()]

    async def delete(self, patient_user: PatientUser) -> None:
        await self.db.delete(patient_user)
        await self.db.flush()
