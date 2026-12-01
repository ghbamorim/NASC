from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.load_from_pydantic import LoadFromPydantic
from app.models.child import Child
from app.schemas.child import ChildCreate, ChildPatch, ChildUpdate


class ChildRepository(LoadFromPydantic):
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, child: ChildCreate) -> Child:
        result = Child(**child.model_dump())

        self.db.add(result)
        await self.db.flush()
        return result

    async def get(self, child_id: UUID) -> Child | None:
        return await self.db.get(Child, child_id)

    async def update(self, child_id: UUID, data: ChildUpdate | ChildPatch) -> Child:
        is_patch = isinstance(data, ChildPatch)

        child = await self.get(child_id)
        if child is None:
            raise NotFoundError("Child")

        self.load_from_pydantic(
            child,
            data,
            exclude_unset=is_patch,
        )

        await self.db.flush()
        return child

    async def delete_child(self, child_id: UUID) -> None:
        child = await self.get(child_id)
        if child is None:
            raise NotFoundError("Child")

        await self.db.delete(child)

    async def get_all(self) -> list[Child]:
        stmt = select(Child)
        result = await self.db.execute(stmt)

        return list(result.scalars().all())
