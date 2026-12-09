from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.load_from_pydantic import LoadFromPydantic
from app.models.patient import Patient
from app.schemas.patient import (
    LINK_FIELDS,
    PatientCreate,
    PatientPatch,
    PatientUpdate,
)


class PatientRepository(LoadFromPydantic):
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, patient: PatientCreate) -> Patient:
        result = Patient(**patient.model_dump(exclude=LINK_FIELDS))

        self.db.add(result)
        await self.db.flush()
        return result

    async def get(self, patient_id: UUID) -> Patient | None:
        return await self.db.get(Patient, patient_id)

    async def update(
        self, patient_id: UUID, data: PatientUpdate | PatientPatch
    ) -> Patient:
        is_patch = isinstance(data, PatientPatch)

        patient = await self.get(patient_id)
        if patient is None:
            raise NotFoundError("Patient")

        self.load_from_pydantic(
            patient,
            data,
            exclude_unset=is_patch,
        )

        await self.db.flush()
        return patient

    async def delete_patient(self, patient_id: UUID) -> None:
        patient = await self.get(patient_id)
        if patient is None:
            raise NotFoundError("Patient")

        await self.db.delete(patient)

    async def get_all(self) -> list[Patient]:
        stmt = select(Patient)
        result = await self.db.execute(stmt)

        return list(result.scalars().all())
