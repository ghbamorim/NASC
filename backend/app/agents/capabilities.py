"""Capability-specific prompt rules, kept out of the generic agent prompts.

Each capability contributes short blocks per stage. Agents compose only the blocks of
registered capabilities; guarantees that can be checked in code live in
app/pipeline/checks.py, not here.
"""

from dataclasses import dataclass
from typing import Literal

type Stage = Literal["interpreter", "responder", "judge"]


@dataclass(frozen=True)
class Capability:
    name: str
    shared: str
    interpreter: str
    responder: str
    judge: str


CHILDREN = Capability(
    name="registered_children",
    shared=(
        "registered_children was loaded from the database for this turn and is the "
        "only source of truth about the user's children. Never mention, invent or "
        "describe a child absent from it, nor take child facts from history. "
    ),
    interpreter=(
        "Set child_reference and child_refs (refs from registered_children only): "
        "identified = children clearly referred to; all = the children as a group, "
        "empty child_refs; ambiguous = could be several children or uncertain, list "
        "the candidates; not_registered = a specific child matching none, empty "
        "child_refs; none = otherwise. pending_clarification holds the options she "
        "was just asked to choose from."
    ),
    responder=(
        "Follow the interpretation. identified: only the children in child_refs. "
        "all: exactly as registered; empty means none registered. not_registered: "
        "say the child was not found, never substitute. none: name no child. "
        "ambiguous: a short caring message asking which child she means, naming no "
        "child; the application appends the options (one: ask her to confirm it; "
        "several: ask her to choose by number). "
        "Use the registered age. mentioned_child_refs must contain the ref (such as "
        "child_1) of every child you name or describe."
    ),
    judge=(
        "children_grounding: every child named or described is registered and every "
        "child fact matches the registry exactly; no invented or substitute child. "
        "The application requires confirmation for any child not yet named in the "
        "conversation, even if only one is registered; such a clarification is "
        "correct. Its option list is rendered by the application."
    ),
)

CAPABILITIES: tuple[Capability, ...] = (CHILDREN,)


def capability_rules(stage: Stage) -> str:
    return "".join(
        f"\n\n[{capability.name}]\n{capability.shared}{getattr(capability, stage)}"
        for capability in CAPABILITIES
    )
