from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.patient_condition import PatientCondition
from app.models.user import User
from app.repositories.clinical_condition import ClinicalConditionRepository
from app.repositories.patient import PatientRepository
from app.repositories.patient_condition import PatientConditionRepository
from app.repositories.patient_user import PatientUserRepository


class PatientConditionService:
    """Associates clinical conditions with a patient on behalf of an acting user.

    Access is checked here, not in the router: an administrator manages any patient,
    and a user linked to the patient manages that patient's conditions. The same rules
    therefore apply to the admin panel and to future user-facing entry points.
    """

    def __init__(
        self,
        db: AsyncSession,
        repository: PatientConditionRepository | None = None,
        patient_repository: PatientRepository | None = None,
        patient_user_repository: PatientUserRepository | None = None,
        condition_repository: ClinicalConditionRepository | None = None,
    ) -> None:
        self.repository = repository or PatientConditionRepository(db)
        self.patient_repository = patient_repository or PatientRepository(db)
        self.patient_user_repository = patient_user_repository or PatientUserRepository(
            db
        )
        self.condition_repository = condition_repository or ClinicalConditionRepository(
            db
        )

    async def _check_access(self, patient_id: UUID, actor: User) -> None:
        # A patient the actor cannot manage is reported as missing, not forbidden.
        patient = await self.patient_repository.get(patient_id)
        if patient is None or not (
            actor.is_admin
            or await self.patient_user_repository.get(patient_id, actor.id) is not None
        ):
            raise NotFoundError("Patient")

    async def get_conditions(
        self, patient_id: UUID, actor: User
    ) -> list[PatientCondition]:
        await self._check_access(patient_id, actor)
        return await self.repository.get_by_patient(patient_id)

    async def add_condition(
        self, patient_id: UUID, condition_id: UUID, actor: User
    ) -> PatientCondition:
        await self._check_access(patient_id, actor)

        existing = await self.repository.get(patient_id, condition_id)
        if existing is not None:
            return existing

        condition = await self.condition_repository.get(condition_id)
        if condition is None:
            raise NotFoundError("Clinical condition")
        if not condition.is_active:
            raise ConflictError("The clinical condition is inactive")

        return await self.repository.create(patient_id, condition_id, actor.id)

    async def remove_condition(
        self, patient_id: UUID, condition_id: UUID, actor: User
    ) -> None:
        await self._check_access(patient_id, actor)

        patient_condition = await self.repository.get(patient_id, condition_id)
        if patient_condition is None:
            raise NotFoundError("Patient condition")

        await self.repository.delete(patient_condition)
