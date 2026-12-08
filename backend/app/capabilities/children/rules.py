"""Deterministic rules of the registered-children capability.

They work on ChildSelection, the capability's part of the interpretation, and return
a new selection plus a reason when they change it.
"""

import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.messages import ModelMessage

from app.capabilities.children.records import RegisteredChildren, normalize_text

REF_PATTERN = re.compile(r"\bchild_\d+\b", re.IGNORECASE)

OPTION_WORDS = {
    "um": 1, "uma": 1, "primeiro": 1, "primeira": 1,
    "dois": 2, "duas": 2, "segundo": 2, "segunda": 2,
    "tres": 3, "terceiro": 3, "terceira": 3,
    "quatro": 4, "quarto": 4, "quarta": 4,
    "cinco": 5, "quinto": 5, "quinta": 5,
}  # fmt: skip
OPTION_PATTERN = re.compile(
    r"^(?:(?:e|eh|quero|a|o|opcao|numero|num|n|no)\s+)*"
    r"(\d+|" + "|".join(OPTION_WORDS) + r")$"
)


class ChildReference(StrEnum):
    NONE = "none"
    IDENTIFIED = "identified"
    ALL = "all"
    AMBIGUOUS = "ambiguous"
    NOT_REGISTERED = "not_registered"


class ChildSelection(BaseModel):
    """The children part of an interpretation."""

    model_config = ConfigDict(extra="ignore")

    child_reference: ChildReference
    child_refs: list[str] = Field(default_factory=list)

    @classmethod
    def of(cls, interpretation: BaseModel) -> "ChildSelection":
        return cls.model_validate(interpretation.model_dump())

    def fields(self) -> dict[str, Any]:
        return {"child_reference": self.child_reference, "child_refs": self.child_refs}


type Change = tuple[ChildSelection, str] | None


def check_selection(
    selection: ChildSelection, children: RegisteredChildren
) -> list[str]:
    refs = selection.child_refs
    issues: list[str] = []
    unknown = [ref for ref in refs if ref not in children.refs]
    if unknown:
        issues.append(f"child_refs not registered: {', '.join(unknown)}")
    if len(set(refs)) != len(refs):
        issues.append("child_refs contains duplicates")
    reference = selection.child_reference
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


def selected_option(message: str) -> int | None:
    """Option number when the whole message is a selection like "3" or "a segunda"."""
    match = OPTION_PATTERN.match(normalize_text(message))
    if match is None:
        return None
    value = match.group(1)
    return int(value) if value.isdigit() else OPTION_WORDS[value]


def resolve_option_selection(
    message: str, pending: list[str], children: RegisteredChildren
) -> Change:
    """A bare option number refers to the options last shown, never to registry
    order. A number with no matching option requires asking again."""
    option = selected_option(message)
    if option is None:
        return None
    if 1 <= option <= len(pending):
        return (
            ChildSelection(
                child_reference=ChildReference.IDENTIFIED,
                child_refs=[pending[option - 1]],
            ),
            f"the user selected option {option} of pending_clarification",
        )
    return (
        ChildSelection(
            child_reference=ChildReference.AMBIGUOUS,
            child_refs=pending or children.refs,
        ),
        f"option {option} matches no option currently offered, so the user must choose "
        + "again",
    )


def require_child_evidence(
    selection: ChildSelection,
    message: str,
    history: list[ModelMessage],
    pending: list[str],
    children: RegisteredChildren,
) -> Change:
    """An identified child must be named in the message or the conversation, or be
    an option the user was just asked to choose from. Otherwise ask to confirm."""
    if selection.child_reference != ChildReference.IDENTIFIED:
        return None
    evidenced = (
        children.named_in(message)
        | children.named_in(history_text(history))
        | set(pending)
    )
    missing = [ref for ref in selection.child_refs if ref not in evidenced]
    if not missing:
        return None
    return (
        ChildSelection(child_reference=ChildReference.AMBIGUOUS, child_refs=missing),
        "confirmation required because the child was not named in this conversation",
    )


def single_child(selection: ChildSelection, children: RegisteredChildren) -> Change:
    """With only one registered child there is nothing to clarify."""
    if len(children.refs) != 1 or selection.child_reference != ChildReference.AMBIGUOUS:
        return None
    return (
        ChildSelection(
            child_reference=ChildReference.IDENTIFIED, child_refs=children.refs
        ),
        "only one child is registered, so no confirmation is needed",
    )


def registry_order(
    selection: ChildSelection, children: RegisteredChildren
) -> ChildSelection:
    """Clarification options always follow registry order, not model order."""
    chosen = set(selection.child_refs)
    ordered = [ref for ref in children.refs if ref in chosen]
    return selection.model_copy(update={"child_refs": ordered})


def allowed_mentions(
    selection: ChildSelection, children: RegisteredChildren
) -> set[str]:
    match selection.child_reference:
        case ChildReference.IDENTIFIED:
            return set(selection.child_refs)
        case ChildReference.ALL | ChildReference.NOT_REGISTERED:
            return set(children.refs)
        case _:
            return set()


def mentioned_refs(
    message: str, declared: list[str], children: RegisteredChildren
) -> set[str]:
    """Children the message refers to: declared by the model or named in the text."""
    return (set(declared) & set(children.refs)) | children.named_in(message)


def check_mentions(
    message: str,
    mentioned: list[str],
    selection: ChildSelection,
    children: RegisteredChildren,
) -> list[str]:
    issues: list[str] = []
    if REF_PATTERN.search(message):
        issues.append("Message exposes an internal child reference")
    declared = set(mentioned)
    unknown = declared - set(children.refs)
    if unknown:
        issues.append(f"Declared children not registered: {', '.join(sorted(unknown))}")
    # Names are detected by code, so a named child counts as mentioned even when the
    # model forgot to declare it; the declaration covers descriptions without names.
    not_allowed = mentioned_refs(message, mentioned, children) - allowed_mentions(
        selection, children
    )
    if not_allowed:
        issues.append(
            f"Message mentions children outside the interpretation "
            f"'{selection.child_reference}': "
            + ", ".join(children.get(ref).name for ref in sorted(not_allowed))
        )
    return issues


def render_options(
    message: str, selection: ChildSelection, children: RegisteredChildren
) -> str:
    """Clarification options are rendered by code so their order is exact."""
    if selection.child_reference != ChildReference.AMBIGUOUS:
        return message
    refs = selection.child_refs
    if len(refs) == 1:
        options = f"• {children.describe(refs[0])}"
    else:
        options = "\n".join(
            f"{number}. {children.describe(ref)}"
            for number, ref in enumerate(refs, start=1)
        )
    return f"{message.rstrip()}\n\n{options}"
