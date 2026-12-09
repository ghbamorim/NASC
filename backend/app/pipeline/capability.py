"""Extension point of the chat pipeline.

A capability (registered patients, and future ones) plugs into every stage through
these hooks. The pipeline core never knows what a capability is about: it only calls
the hooks of the registered capabilities, in registration order.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.pipeline.contracts import DraftResponse, Interpretation

if TYPE_CHECKING:
    from app.pipeline.context import PipelineContext

type Stage = Literal["interpreter", "responder", "judge"]


@dataclass(frozen=True)
class Prompts:
    """Short prompt blocks a capability adds to each agent's generic instructions."""

    shared: str
    interpreter: str
    responder: str
    judge: str


class CapabilityTurn:
    """Data and rules of one capability for one turn. Hooks default to no-ops."""

    name: str = ""
    intents: tuple[str, ...] = ()

    def interpretation_fields(self) -> dict[str, Any]:
        """Extra fields the interpreter must produce (pydantic create_model specs)."""
        return {}

    def draft_fields(self) -> dict[str, Any]:
        """Extra fields the responder must produce (pydantic create_model specs)."""
        return {}

    def payload(
        self,
        stage: Stage,
        payload: dict[str, Any],
        interpretation: Interpretation | None,
    ) -> None:
        """Add this capability's data to a stage payload, or restrict it."""

    def check_interpretation(self, interpretation: Interpretation) -> list[str]:
        return []

    def refine(
        self, interpretation: Interpretation, context: "PipelineContext"
    ) -> Interpretation:
        """Apply deterministic rules to a valid interpretation."""
        return interpretation

    def check_draft(
        self, draft: DraftResponse, interpretation: Interpretation
    ) -> list[str]:
        return []

    def render(self, message: str, interpretation: Interpretation) -> str:
        """Final message composition done by code, e.g. option lists."""
        return message

    def state(
        self, interpretation: Interpretation, draft: DraftResponse
    ) -> dict[str, Any] | None:
        """State saved with the approved reply and handed back on the next turn."""
        return None

    def response_type(
        self, interpretation: Interpretation, draft: DraftResponse
    ) -> str | None:
        return None


class Capability(Protocol):
    name: str
    prompts: Prompts

    async def start_turn(
        self, db: AsyncSession, user_id: UUID, state: dict[str, Any] | None
    ) -> CapabilityTurn:
        """Load authoritative data for this turn, with the state of the last reply."""
        ...


def capability_rules(capabilities: tuple[Capability, ...], stage: Stage) -> str:
    return "".join(
        f"\n\n[{c.name}]\n{c.prompts.shared}{getattr(c.prompts, stage)}"
        for c in capabilities
    )
