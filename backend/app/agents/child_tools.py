import logging
import unicodedata

from pydantic_ai import RunContext

from app.agents.dependencies import AgentDependencies
from app.models.child import Child
from app.repositories.child_user import ChildUserRepository

logger = logging.getLogger(__name__)


async def list_children(
    ctx: RunContext[AgentDependencies],
) -> list[dict[str, str | None]]:
    """
    Retrieve children currently linked to the authenticated user.
    Use when the user asks to list or count their linked children.
    Never invent child information or expose internal identifiers.
    An empty result means no children are currently linked.
    """
    logger.info("LIST_CHILDREN_STARTED")

    repository = ChildUserRepository(ctx.deps.db)
    children = await repository.get_children_by_user(ctx.deps.user_id)

    result = [
        {
            "id": str(child.id),
            "name": child.name,
            "nickname": child.nickname,
        }
        for child in children
    ]

    ctx.deps.record_tool_result("list_children", result)

    logger.info("LIST_CHILDREN_COMPLETED count=%d", len(result))

    return result


def _normalize_reference(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold().strip())
    return " ".join(
        "".join(c for c in normalized if not unicodedata.combining(c)).split()
    )


def _match_child_reference(
    reference: str, children: list[Child]
) -> tuple[str, list[Child]]:
    normalized = _normalize_reference(reference)
    if not normalized:
        return "not_found", []
    matches = [
        child
        for child in children
        if normalized == _normalize_reference(child.name)
        or (
            child.nickname is not None
            and normalized == _normalize_reference(child.nickname)
        )
    ]
    if not matches:
        return "not_found", []
    return ("resolved", matches) if len(matches) == 1 else ("ambiguous", matches)


async def resolve_child(
    ctx: RunContext[AgentDependencies], reference: str
) -> dict[str, object]:
    """Resolve a child by exact name or nickname among the authenticated user linked children. Never choose among multiple matches."""
    logger.info("RESOLVE_CHILD_STARTED")
    repository = ChildUserRepository(ctx.deps.db)
    children = await repository.get_children_by_user(ctx.deps.user_id)
    status, matches = _match_child_reference(reference, children)
    result: dict[str, object] = {
        "status": status,
        "candidates": [
            {"id": str(child.id), "name": child.name, "nickname": child.nickname}
            for child in matches
        ],
    }
    if status == "resolved":
        result["child_id"] = str(matches[0].id)
    ctx.deps.record_tool_result("resolve_child", result)
    logger.info("RESOLVE_CHILD_COMPLETED status=%s candidates=%d", status, len(matches))
    return result
