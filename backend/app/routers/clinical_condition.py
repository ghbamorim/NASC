from uuid import UUID

from fastapi import APIRouter, Response, status

from app.core.auth import CurrentAdminUser
from app.core.dependencies.database import DbSession
from app.schemas.clinical_condition import (
    ClinicalConditionCreate,
    ClinicalConditionPatch,
    ClinicalConditionResponse,
    ClinicalConditionUpdate,
    ConditionCategoryData,
    ConditionCategoryResponse,
)
from app.services.clinical_condition import ClinicalConditionService

router = APIRouter(prefix="/clinical-conditions", tags=["Clinical conditions"])

# Categories (declared before /{condition_id})


@router.post(
    "/categories",
    response_model=ConditionCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    data: ConditionCategoryData, db: DbSession, _: CurrentAdminUser
) -> ConditionCategoryResponse:
    category = await ClinicalConditionService(db).create_category(data)
    return ConditionCategoryResponse.model_validate(category)


@router.get("/categories", response_model=list[ConditionCategoryResponse])
async def get_categories(
    db: DbSession, _: CurrentAdminUser
) -> list[ConditionCategoryResponse]:
    categories = await ClinicalConditionService(db).get_categories()
    return [ConditionCategoryResponse.model_validate(c) for c in categories]


@router.get("/categories/{category_id}", response_model=ConditionCategoryResponse)
async def get_category(
    category_id: UUID, db: DbSession, _: CurrentAdminUser
) -> ConditionCategoryResponse:
    category = await ClinicalConditionService(db).get_category(category_id)
    return ConditionCategoryResponse.model_validate(category)


@router.put("/categories/{category_id}", response_model=ConditionCategoryResponse)
async def update_category(
    category_id: UUID,
    data: ConditionCategoryData,
    db: DbSession,
    _: CurrentAdminUser,
) -> ConditionCategoryResponse:
    category = await ClinicalConditionService(db).update_category(category_id, data)
    return ConditionCategoryResponse.model_validate(category)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: UUID, db: DbSession, _: CurrentAdminUser
) -> Response:
    await ClinicalConditionService(db).delete_category(category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Conditions


@router.post(
    "", response_model=ClinicalConditionResponse, status_code=status.HTTP_201_CREATED
)
async def create_condition(
    data: ClinicalConditionCreate, db: DbSession, _: CurrentAdminUser
) -> ClinicalConditionResponse:
    condition = await ClinicalConditionService(db).create_condition(data)
    return ClinicalConditionResponse.model_validate(condition)


@router.get("", response_model=list[ClinicalConditionResponse])
async def get_conditions(
    db: DbSession, _: CurrentAdminUser
) -> list[ClinicalConditionResponse]:
    conditions = await ClinicalConditionService(db).get_conditions()
    return [ClinicalConditionResponse.model_validate(c) for c in conditions]


@router.get("/{condition_id}", response_model=ClinicalConditionResponse)
async def get_condition(
    condition_id: UUID, db: DbSession, _: CurrentAdminUser
) -> ClinicalConditionResponse:
    condition = await ClinicalConditionService(db).get_condition(condition_id)
    return ClinicalConditionResponse.model_validate(condition)


@router.put("/{condition_id}", response_model=ClinicalConditionResponse)
async def update_condition(
    condition_id: UUID,
    data: ClinicalConditionUpdate,
    db: DbSession,
    _: CurrentAdminUser,
) -> ClinicalConditionResponse:
    condition = await ClinicalConditionService(db).update_condition(condition_id, data)
    return ClinicalConditionResponse.model_validate(condition)


@router.patch("/{condition_id}", response_model=ClinicalConditionResponse)
async def patch_condition(
    condition_id: UUID,
    data: ClinicalConditionPatch,
    db: DbSession,
    _: CurrentAdminUser,
) -> ClinicalConditionResponse:
    condition = await ClinicalConditionService(db).update_condition(condition_id, data)
    return ClinicalConditionResponse.model_validate(condition)


@router.delete("/{condition_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_condition(
    condition_id: UUID, db: DbSession, _: CurrentAdminUser
) -> Response:
    await ClinicalConditionService(db).delete_condition(condition_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
