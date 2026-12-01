from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.child import Child
from app.models.child_user import ChildUser
from app.models.user import User


class ChildUserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, child_id: UUID, user_id: UUID) -> ChildUser:
        child_user = ChildUser(
            child_id=child_id,
            user_id=user_id,
        )

        self.db.add(child_user)
        await self.db.flush()

        return child_user

    async def get(self, child_id: UUID, user_id: UUID) -> ChildUser | None:
        return await self.db.get(ChildUser, (child_id, user_id))

    async def get_users_by_child(self, child_id: UUID) -> list[User]:
        stmt = (
            select(User)
            .join(ChildUser, ChildUser.user_id == User.id)
            .where(ChildUser.child_id == child_id)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_children_by_user(self, user_id: UUID) -> list[Child]:
        stmt = (
            select(Child)
            .join(ChildUser, ChildUser.child_id == Child.id)
            .where(ChildUser.user_id == user_id)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def delete(self, child_user: ChildUser) -> None:
        await self.db.delete(child_user)
        await self.db.flush()
