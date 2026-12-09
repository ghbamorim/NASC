from uuid import UUID

from fastapi import APIRouter, Response, status

from app.core.auth import CurrentAdminUser
from app.core.dependencies.database import DbSession
from app.schemas.patient import (
    LinkedPatientResponse,
    LinkedUserResponse,
    PatientCreate,
    PatientPatch,
    PatientResponse,
    PatientUpdate,
    PatientUserLink,
)
from app.schemas.patient_condition import PatientConditionResponse
from app.services.patient import PatientService
from app.services.patient_condition import PatientConditionService

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.post("", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    data: PatientCreate, db: DbSession, user: CurrentAdminUser
) -> PatientResponse:
    patient = await PatientService(db).create_patient(data, user)
    return PatientResponse.model_validate(patient)


@router.get("", response_model=list[PatientResponse])
async def get_patients(db: DbSession, _: CurrentAdminUser) -> list[PatientResponse]:
    patients = await PatientService(db).get_patients()
    return [PatientResponse.model_validate(patient) for patient in patients]


@router.get("/users/{user_id}", response_model=list[LinkedPatientResponse])
async def get_patients_by_user(
    user_id: UUID, db: DbSession, _: CurrentAdminUser
) -> list[LinkedPatientResponse]:
    links = await PatientService(db).get_patients_by_user(user_id)
    return [
        LinkedPatientResponse.of(patient, relationship)
        for patient, relationship in links
    ]


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: UUID, db: DbSession, _: CurrentAdminUser
) -> PatientResponse:
    patient = await PatientService(db).get_patient(patient_id)
    return PatientResponse.model_validate(patient)


@router.put("/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: UUID, data: PatientUpdate, db: DbSession, _: CurrentAdminUser
) -> PatientResponse:
    patient = await PatientService(db).update_patient(patient_id, data)
    return PatientResponse.model_validate(patient)


@router.patch("/{patient_id}", response_model=PatientResponse)
async def patch_patient(
    patient_id: UUID, data: PatientPatch, db: DbSession, _: CurrentAdminUser
) -> PatientResponse:
    patient = await PatientService(db).update_patient(patient_id, data)
    return PatientResponse.model_validate(patient)


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_patient(
    patient_id: UUID, db: DbSession, _: CurrentAdminUser
) -> Response:
    await PatientService(db).delete_patient(patient_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{patient_id}/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def link_user(
    patient_id: UUID,
    user_id: UUID,
    data: PatientUserLink,
    db: DbSession,
    _: CurrentAdminUser,
) -> Response:
    await PatientService(db).link_user(patient_id, user_id, data.relationship)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{patient_id}/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_user(
    patient_id: UUID, user_id: UUID, db: DbSession, _: CurrentAdminUser
) -> Response:
    await PatientService(db).unlink_user(patient_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{patient_id}/users", response_model=list[LinkedUserResponse])
async def get_users_by_patient(
    patient_id: UUID, db: DbSession, _: CurrentAdminUser
) -> list[LinkedUserResponse]:
    links = await PatientService(db).get_users_by_patient(patient_id)
    return [LinkedUserResponse.of(user, relationship) for user, relationship in links]


@router.get("/{patient_id}/conditions", response_model=list[PatientConditionResponse])
async def get_patient_conditions(
    patient_id: UUID, db: DbSession, user: CurrentAdminUser
) -> list[PatientConditionResponse]:
    conditions = await PatientConditionService(db).get_conditions(patient_id, user)
    return [PatientConditionResponse.model_validate(c) for c in conditions]


@router.put(
    "/{patient_id}/conditions/{condition_id}", response_model=PatientConditionResponse
)
async def add_patient_condition(
    patient_id: UUID, condition_id: UUID, db: DbSession, user: CurrentAdminUser
) -> PatientConditionResponse:
    patient_condition = await PatientConditionService(db).add_condition(
        patient_id, condition_id, user
    )
    return PatientConditionResponse.model_validate(patient_condition)


@router.delete(
    "/{patient_id}/conditions/{condition_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_patient_condition(
    patient_id: UUID, condition_id: UUID, db: DbSession, user: CurrentAdminUser
) -> Response:
    await PatientConditionService(db).remove_condition(patient_id, condition_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
