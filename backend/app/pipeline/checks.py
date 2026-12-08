"""Deterministic checks. They run before any LLM review and cannot be overridden."""

import re

from pydantic_ai.messages import ModelMessage

from app.pipeline.children import RegisteredChildren
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import ChildReference, DraftResponse, Interpretation

UUID_PATTERN = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE
)
REF_PATTERN = re.compile(r"\bchild_\d+\b", re.IGNORECASE)


def check_interpretation(
    interpretation: Interpretation, children: RegisteredChildren
) -> list[str]:
    refs = interpretation.child_refs
    issues: list[str] = []
    unknown = [ref for ref in refs if ref not in children.refs]
    if unknown:
        issues.append(f"child_refs not registered: {', '.join(unknown)}")
    if len(set(refs)) != len(refs):
        issues.append("child_refs contains duplicates")
    reference = interpretation.child_reference
    if reference in (ChildReference.IDENTIFIED, ChildReference.AMBIGUOUS):
        if not refs:
            issues.append(f"child_reference '{reference}' requires child_refs")
    elif refs:
        issues.append(f"child_reference '{reference}' must have empty child_refs")
    return issues


def history_text(history: list[ModelMessage]) -> str:
    texts: list[str] = []
    for message in history:
        for part in message.parts:
            content = getattr(part, "content", None)
            if isinstance(content, str):
                texts.append(content)
    return " ".join(texts)


def require_child_evidence(
    interpretation: Interpretation, context: PipelineContext
) -> Interpretation:
    """An identified child must be named in the message or the conversation, or be
    an option the mother was just asked to choose from. Otherwise ask to confirm."""
    if interpretation.child_reference != ChildReference.IDENTIFIED:
        return interpretation
    children = context.children
    evidenced = (
        children.named_in(context.message)
        | children.named_in(history_text(context.history))
        | set(context.pending_refs)
    )
    missing = [ref for ref in interpretation.child_refs if ref not in evidenced]
    if not missing:
        return interpretation
    return interpretation.model_copy(
        update={
            "child_reference": ChildReference.AMBIGUOUS,
            "child_refs": missing,
            "reasoning": interpretation.reasoning
            + " [Application rule: confirmation required because the child was not "
            "named in this conversation. This is correct and final.]",
        }
    )


def allowed_mentions(
    interpretation: Interpretation, children: RegisteredChildren
) -> set[str]:
    match interpretation.child_reference:
        case ChildReference.IDENTIFIED:
            return set(interpretation.child_refs)
        case ChildReference.ALL | ChildReference.NOT_REGISTERED:
            return set(children.refs)
        case _:
            return set()


def check_draft(
    draft: DraftResponse,
    interpretation: Interpretation,
    children: RegisteredChildren,
) -> list[str]:
    issues: list[str] = []
    if UUID_PATTERN.search(draft.message) or REF_PATTERN.search(draft.message):
        issues.append("Message exposes an internal identifier or reference")
    declared = set(draft.mentioned_child_refs)
    unknown = declared - set(children.refs)
    if unknown:
        issues.append(f"Declared children not registered: {', '.join(sorted(unknown))}")
    named = children.named_in(draft.message)
    undeclared = named - declared
    if undeclared:
        issues.append(
            "Registered children named but not declared in mentioned_child_refs: "
            + ", ".join(children.get(ref).name for ref in sorted(undeclared))
        )
    not_allowed = (declared | named) - allowed_mentions(interpretation, children)
    if not_allowed:
        issues.append(
            f"Message mentions children outside the interpretation "
            f"'{interpretation.child_reference}': "
            + ", ".join(children.get(ref).name for ref in sorted(not_allowed))
        )
    return issues


def render_message(
    draft: DraftResponse,
    interpretation: Interpretation,
    children: RegisteredChildren,
) -> str:
    """Clarification options are rendered by code so their order is exact."""
    if interpretation.child_reference != ChildReference.AMBIGUOUS:
        return draft.message
    refs = interpretation.child_refs
    if len(refs) == 1:
        options = f"• {children.describe(refs[0])}"
    else:
        options = "\n".join(
            f"{number}. {children.describe(ref)}"
            for number, ref in enumerate(refs, start=1)
        )
    return f"{draft.message.rstrip()}\n\n{options}"
