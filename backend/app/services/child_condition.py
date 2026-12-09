from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.child_condition import ChildCondition
from app.models.user import User
from app.repositories.child import ChildRepository
from app.repositories.child_condition import ChildConditionRepository
from app.repositories.child_user import ChildUserRepository
from app.repositories.clinical_condition import ClinicalConditionRepository


class ChildConditionService:
    """Associates clinical conditions with a child on behalf of an acting user.

    Access is checked here, not in the router: an administrator manages any child,
    and a user linked to the child manages that child's conditions. The same rules
    therefore apply to the admin panel and to future user-facing entry points.
    """

    def __init__(
        self,
        db: AsyncSession,
        repository: ChildConditionRepository | None = None,
        child_repository: ChildRepository | None = None,
        child_user_repository: ChildUserRepository | None = None,
        condition_repository: ClinicalConditionRepository | None = None,
    ) -> None:
        self.repository = repository or ChildConditionRepository(db)
        self.child_repository = child_repository or ChildRepository(db)
        self.child_user_repository = child_user_repository or ChildUserRepository(db)
        self.condition_repository = condition_repository or ClinicalConditionRepository(
            db
        )

    async def _check_access(self, child_id: UUID, actor: User) -> None:
        # A child the actor cannot manage is reported as missing, not forbidden.
        child = await self.child_repository.get(child_id)
        if child is None or not (
            actor.is_admin
            or await self.child_user_repository.get(child_id, actor.id) is not None
        ):
            raise NotFoundError("Child")

    async def get_conditions(self, child_id: UUID, actor: User) -> list[ChildCondition]:
        await self._check_access(child_id, actor)
        return await self.repository.get_by_child(child_id)

    async def add_condition(
        self, child_id: UUID, condition_id: UUID, actor: User
    ) -> ChildCondition:
        await self._check_access(child_id, actor)

        existing = await self.repository.get(child_id, condition_id)
        if existing is not None:
            return existing

        condition = await self.condition_repository.get(condition_id)
        if condition is None:
            raise NotFoundError("Clinical condition")
        if not condition.is_active:
            raise ConflictError("The clinical condition is inactive")

        return await self.repository.create(child_id, condition_id, actor.id)

    async def remove_condition(
        self, child_id: UUID, condition_id: UUID, actor: User
    ) -> None:
        await self._check_access(child_id, actor)

        child_condition = await self.repository.get(child_id, condition_id)
        if child_condition is None:
            raise NotFoundError("Child condition")

        await self.repository.delete(child_condition)
