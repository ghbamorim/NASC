from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentAdminUser
from app.core.dependencies.database import DbSession
from app.schemas.clinical_condition import (
    ClinicalConditionCreate,
    ClinicalConditionResponse,
)
from app.services.clinical_condition import ClinicalConditionService

router = APIRouter(
    prefix="/clinical-conditions",
    tags=["Clinical Conditions"],
)


@router.post(
    "",
    response_model=ClinicalConditionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_clinical_condition(
    data: ClinicalConditionCreate,
    db: DbSession,
    _: CurrentAdminUser,
) -> ClinicalConditionResponse:
    try:
        condition = await ClinicalConditionService(db).create_clinical_condition(
            data,
        )
    except (ValueError, IntegrityError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Clinical condition code already exists",
        ) from exc

    return ClinicalConditionResponse.model_validate(condition)


@router.get("", response_model=list[ClinicalConditionResponse])
async def get_clinical_conditions(
    db: DbSession,
    _: CurrentAdminUser,
) -> list[ClinicalConditionResponse]:
    conditions = await ClinicalConditionService(db).get_clinical_conditions()

    return [
        ClinicalConditionResponse.model_validate(condition) for condition in conditions
    ]


@router.get("/{condition_id}", response_model=ClinicalConditionResponse)
async def get_clinical_condition(
    condition_id: UUID,
    db: DbSession,
    _: CurrentAdminUser,
) -> ClinicalConditionResponse:
    condition = await ClinicalConditionService(db).get_clinical_condition(
        condition_id,
    )

    return ClinicalConditionResponse.model_validate(condition)
