from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.patient import Patient
from app.models.patient_user import PatientRelationship, PatientUser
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
        # Serialize nickname updates and links (nicknames and self links) until the
        # transaction ends.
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

    async def create_patient(
        self, patient: PatientCreate, current_user: User
    ) -> Patient:
        """Every patient is created linked to a user: the given one, or the caller."""
        created = await self.patient_repository.create(patient)
        await self.link_user(
            created.id, patient.user_id or current_user.id, patient.relationship
        )
        return created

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

    async def _validate_self(self, patient_id: UUID, user_id: UUID) -> None:
        """A user is at most one patient, and a patient is at most one user."""
        links = await self.patient_user_repository.get_self_links(patient_id, user_id)
        for link in links:
            if link.user_id == user_id and link.patient_id != patient_id:
                raise ConflictError("The user is already linked as a patient")
            if link.patient_id == patient_id and link.user_id != user_id:
                raise ConflictError("The patient is already linked to a user as self")

    async def link_user(
        self, patient_id: UUID, user_id: UUID, relationship: PatientRelationship
    ) -> PatientUser:
        """Create the link, or change the relationship of an existing one."""
        await self._lock_nickname_changes()
        patient = await self.get_patient(patient_id)

        user = await self.user_repository.get(user_id)
        if user is None:
            raise NotFoundError("User")

        if relationship == PatientRelationship.SELF:
            await self._validate_self(patient_id, user_id)

        existing = await self.patient_user_repository.get(patient_id, user_id)
        if existing is not None:
            existing.relationship = relationship
            await self.db.flush()
            return existing

        await self._validate_nickname(patient_id, user_id, patient.nickname)
        return await self.patient_user_repository.create(
            patient_id, user_id, relationship
        )

    async def unlink_user(self, patient_id: UUID, user_id: UUID) -> None:
        patient_user = await self.patient_user_repository.get(patient_id, user_id)
        if patient_user is None:
            raise NotFoundError("PatientUser")

        await self.patient_user_repository.delete(patient_user)

    async def get_users_by_patient(self, patient_id: UUID) -> list[tuple[User, str]]:
        """Linked users with their relationship to the patient."""
        await self.get_patient(patient_id)
        return await self.patient_user_repository.get_user_links(patient_id)

    async def get_patients_by_user(self, user_id: UUID) -> list[tuple[Patient, str]]:
        """Linked patients with the user's relationship to each."""
        user = await self.user_repository.get(user_id)
        if user is None:
            raise NotFoundError("User")

        return await self.patient_user_repository.get_patient_links(user_id)
