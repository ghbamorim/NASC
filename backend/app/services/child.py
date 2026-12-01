from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.child import Child
from app.models.child_user import ChildUser
from app.models.user import User
from app.repositories.child import ChildRepository
from app.repositories.child_user import ChildUserRepository
from app.repositories.user import UserRepository
from app.schemas.child import ChildCreate, ChildPatch, ChildUpdate


class ChildService:
    def __init__(
        self,
        db: AsyncSession,
        child_repository: ChildRepository | None = None,
        child_user_repository: ChildUserRepository | None = None,
        user_repository: UserRepository | None = None,
    ) -> None:
        self.db = db
        self.child_repository = child_repository or ChildRepository(db)
        self.child_user_repository = child_user_repository or ChildUserRepository(db)
        self.user_repository = user_repository or UserRepository(db)

    async def get_child(self, child_id: UUID) -> Child:
        result = await self.child_repository.get(child_id)
        if result is None:
            raise NotFoundError("Child")
        return result

    async def get_children(self) -> list[Child]:
        return await self.child_repository.get_all()

    async def create_child(self, child: ChildCreate) -> Child:
        return await self.child_repository.create(child)

    async def update_child(
        self, child_id: UUID, data: ChildUpdate | ChildPatch
    ) -> Child:
        return await self.child_repository.update(child_id, data)

    async def delete_child(self, child_id: UUID) -> None:
        await self.child_repository.delete_child(child_id)

    async def link_user(self, child_id: UUID, user_id: UUID) -> ChildUser:
        await self.get_child(child_id)

        user = await self.user_repository.get(user_id)
        if user is None:
            raise NotFoundError("User")

        existing = await self.child_user_repository.get(child_id, user_id)
        if existing is not None:
            return existing

        return await self.child_user_repository.create(child_id, user_id)

    async def unlink_user(self, child_id: UUID, user_id: UUID) -> None:
        child_user = await self.child_user_repository.get(child_id, user_id)
        if child_user is None:
            raise NotFoundError("ChildUser")

        await self.child_user_repository.delete(child_user)

    async def get_users_by_child(self, child_id: UUID) -> list[User]:
        await self.get_child(child_id)
        return await self.child_user_repository.get_users_by_child(child_id)

    async def get_children_by_user(self, user_id: UUID) -> list[Child]:
        user = await self.user_repository.get(user_id)
        if user is None:
            raise NotFoundError("User")

        return await self.child_user_repository.get_children_by_user(user_id)
