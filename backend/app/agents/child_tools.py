import logging
import unicodedata

from pydantic_ai import RunContext

from app.agents.dependencies import AgentDependencies
from app.models.child import Child
from app.repositories.child_user import ChildUserRepository
from app.schemas.child import ChildResolution, ChildResolutionStatus, ChildResponse

logger = logging.getLogger(__name__)


async def list_children(
    ctx: RunContext[AgentDependencies],
) -> list[ChildResponse]:
    """
    Retrieve children currently linked to the authenticated user.
    Use for group listing, counting or filtering linked children, including by sex.
    Never use this tool alone to identify a specific child; resolve_child is mandatory for individual records.
    Never invent child information or expose internal identifiers.
    An empty result means no children are currently linked.
    """
    logger.info("LIST_CHILDREN_STARTED")

    repository = ChildUserRepository(ctx.deps.db)
    children = await repository.get_children_by_user(ctx.deps.user_id)

    result = [ChildResponse.model_validate(child) for child in children]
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
) -> tuple[ChildResolutionStatus, list[Child]]:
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
    if matches:
        return ("resolved", matches) if len(matches) == 1 else ("ambiguous", matches)
    matches = [
        child
        for child in children
        if normalized in _normalize_reference(child.name)
        or (
            child.nickname is not None
            and normalized in _normalize_reference(child.nickname)
        )
    ]
    if not matches:
        return "not_found", []
    return (
        ("confirmation_required", matches)
        if len(matches) == 1
        else ("ambiguous", matches)
    )


async def resolve_child(
    ctx: RunContext[AgentDependencies], reference: str
) -> ChildResolution:
    """
    Mandatory for individual child record requests, including exact or partial names,
    contextual references, selections and confirmations. Do not substitute list_children.
    Pass the original name or nickname without guessing. For contextual selections,
    preserve the order actually presented to the user and revalidate the selected identity.
    resolved: use the authorized matching record.
    ambiguous: present numbered candidates and ask the user to select.
    confirmation_required: ask the user to confirm the sole candidate.
    For either clarification status, stop; do not resolve a guessed candidate in
    the same turn. Only a subsequent user message can confirm the identity.
    not_found: report unavailable access without revealing historical records,
    claiming global absence or substituting another child.
    Reviewers must reject missing routing with retry_classification and bypassed
    calls or clarification with retry_response. Plausible similarity is not confirmation.
    """
    logger.info("RESOLVE_CHILD_STARTED")
    repository = ChildUserRepository(ctx.deps.db)
    children = await repository.get_children_by_user(ctx.deps.user_id)
    status, matches = _match_child_reference(reference, children)
    result = ChildResolution(
        status=status,
        candidates=[ChildResponse.model_validate(child) for child in matches],
        child_id=matches[0].id if status == "resolved" else None,
    )
    ctx.deps.record_tool_result("resolve_child", result)
    logger.info("RESOLVE_CHILD_COMPLETED status=%s candidates=%d", status, len(matches))
    return result
