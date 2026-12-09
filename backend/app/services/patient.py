from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.patient import Patient
from app.models.patient_user import PatientUser
from app.models.user import User
from app.repositories.patient import PatientRepository
from app.repositories.patient_user import PatientUserRepository
from app.repositories.user import UserRepository
from app.schemas.patient import PatientCreate, PatientPatch, PatientUpdate


class PatientService:
    def __init__(
        self,
        db: AsyncSession,
        patient_repository: PatientRepository | None = None,
        patient_user_repository: PatientUserRepository | None = None,
        user_repository: UserRepository | None = None,
    ) -> None:
        self.db = db
        self.patient_repository = patient_repository or PatientRepository(db)
        self.patient_user_repository = patient_user_repository or PatientUserRepository(
            db
        )
        self.user_repository = user_repository or UserRepository(db)

    async def _lock_nickname_changes(self) -> None:
        # Serialize nickname updates and links until the transaction ends.
        await self.db.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended("patient_nickname_changes", 0)
                )
            )
        )

    @staticmethod
    def _normalize_nickname(nickname: str | None) -> str:
        return " ".join((nickname or "").split()).casefold()

    async def _validate_nickname(
        self, patient_id: UUID, user_id: UUID, nickname: str | None
    ) -> None:
        normalized = self._normalize_nickname(nickname)
        if not normalized:
            return

        patients = await self.patient_user_repository.get_patients_by_user(user_id)
        if any(
            patient.id != patient_id
            and self._normalize_nickname(patient.nickname) == normalized
            for patient in patients
        ):
            raise ConflictError(
                "A patient with this nickname is already linked to the user"
            )

    async def get_patient(self, patient_id: UUID) -> Patient:
        result = await self.patient_repository.get(patient_id)
        if result is None:
            raise NotFoundError("Patient")
        return result

    async def get_patients(self) -> list[Patient]:
        return await self.patient_repository.get_all()

    async def create_patient(self, patient: PatientCreate) -> Patient:
        return await self.patient_repository.create(patient)

    async def update_patient(
        self, patient_id: UUID, data: PatientUpdate | PatientPatch
    ) -> Patient:
        if not isinstance(data, PatientPatch) or "nickname" in data.model_fields_set:
            await self._lock_nickname_changes()
            await self.get_patient(patient_id)
            users = await self.patient_user_repository.get_users_by_patient(patient_id)
            for user in users:
                await self._validate_nickname(patient_id, user.id, data.nickname)

        return await self.patient_repository.update(patient_id, data)

    async def delete_patient(self, patient_id: UUID) -> None:
        await self.patient_repository.delete_patient(patient_id)

    async def link_user(self, patient_id: UUID, user_id: UUID) -> PatientUser:
        await self._lock_nickname_changes()
        patient = await self.get_patient(patient_id)

        user = await self.user_repository.get(user_id)
        if user is None:
            raise NotFoundError("User")

        existing = await self.patient_user_repository.get(patient_id, user_id)
        if existing is not None:
            return existing

        await self._validate_nickname(patient_id, user_id, patient.nickname)
        return await self.patient_user_repository.create(patient_id, user_id)

    async def unlink_user(self, patient_id: UUID, user_id: UUID) -> None:
        patient_user = await self.patient_user_repository.get(patient_id, user_id)
        if patient_user is None:
            raise NotFoundError("PatientUser")

        await self.patient_user_repository.delete(patient_user)

    async def get_users_by_patient(self, patient_id: UUID) -> list[User]:
        await self.get_patient(patient_id)
        return await self.patient_user_repository.get_users_by_patient(patient_id)

    async def get_patients_by_user(self, user_id: UUID) -> list[Patient]:
        user = await self.user_repository.get(user_id)
        if user is None:
            raise NotFoundError("User")

        return await self.patient_user_repository.get_patients_by_user(user_id)
