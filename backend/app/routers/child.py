from uuid import UUID

from fastapi import APIRouter, Response, status

from app.core.auth import CurrentAdminUser
from app.core.dependencies.database import DbSession
from app.schemas.child import ChildCreate, ChildPatch, ChildResponse, ChildUpdate
from app.schemas.child_condition import ChildConditionResponse
from app.schemas.user import UserResponse
from app.services.child import ChildService
from app.services.child_condition import ChildConditionService

router = APIRouter(prefix="/children", tags=["Children"])


@router.post("", response_model=ChildResponse, status_code=status.HTTP_201_CREATED)
async def create_child(
    data: ChildCreate, db: DbSession, _: CurrentAdminUser
) -> ChildResponse:
    child = await ChildService(db).create_child(data)
    return ChildResponse.model_validate(child)


@router.get("", response_model=list[ChildResponse])
async def get_children(db: DbSession, _: CurrentAdminUser) -> list[ChildResponse]:
    children = await ChildService(db).get_children()
    return [ChildResponse.model_validate(child) for child in children]


@router.get("/users/{user_id}", response_model=list[ChildResponse])
async def get_children_by_user(
    user_id: UUID, db: DbSession, _: CurrentAdminUser
) -> list[ChildResponse]:
    children = await ChildService(db).get_children_by_user(user_id)
    return [ChildResponse.model_validate(child) for child in children]


@router.get("/{child_id}", response_model=ChildResponse)
async def get_child(
    child_id: UUID, db: DbSession, _: CurrentAdminUser
) -> ChildResponse:
    child = await ChildService(db).get_child(child_id)
    return ChildResponse.model_validate(child)


@router.put("/{child_id}", response_model=ChildResponse)
async def update_child(
    child_id: UUID, data: ChildUpdate, db: DbSession, _: CurrentAdminUser
) -> ChildResponse:
    child = await ChildService(db).update_child(child_id, data)
    return ChildResponse.model_validate(child)


@router.patch("/{child_id}", response_model=ChildResponse)
async def patch_child(
    child_id: UUID, data: ChildPatch, db: DbSession, _: CurrentAdminUser
) -> ChildResponse:
    child = await ChildService(db).update_child(child_id, data)
    return ChildResponse.model_validate(child)


@router.delete("/{child_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_child(child_id: UUID, db: DbSession, _: CurrentAdminUser) -> Response:
    await ChildService(db).delete_child(child_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{child_id}/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def link_user(
    child_id: UUID, user_id: UUID, db: DbSession, _: CurrentAdminUser
) -> Response:
    await ChildService(db).link_user(child_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{child_id}/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_user(
    child_id: UUID, user_id: UUID, db: DbSession, _: CurrentAdminUser
) -> Response:
    await ChildService(db).unlink_user(child_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{child_id}/users", response_model=list[UserResponse])
async def get_users_by_child(
    child_id: UUID, db: DbSession, _: CurrentAdminUser
) -> list[UserResponse]:
    users = await ChildService(db).get_users_by_child(child_id)
    return [UserResponse.model_validate(user) for user in users]


@router.get("/{child_id}/conditions", response_model=list[ChildConditionResponse])
async def get_child_conditions(
    child_id: UUID, db: DbSession, user: CurrentAdminUser
) -> list[ChildConditionResponse]:
    conditions = await ChildConditionService(db).get_conditions(child_id, user)
    return [ChildConditionResponse.model_validate(c) for c in conditions]


@router.put(
    "/{child_id}/conditions/{condition_id}", response_model=ChildConditionResponse
)
async def add_child_condition(
    child_id: UUID, condition_id: UUID, db: DbSession, user: CurrentAdminUser
) -> ChildConditionResponse:
    child_condition = await ChildConditionService(db).add_condition(
        child_id, condition_id, user
    )
    return ChildConditionResponse.model_validate(child_condition)


@router.delete(
    "/{child_id}/conditions/{condition_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_child_condition(
    child_id: UUID, condition_id: UUID, db: DbSession, user: CurrentAdminUser
) -> Response:
    await ChildConditionService(db).remove_condition(child_id, condition_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
