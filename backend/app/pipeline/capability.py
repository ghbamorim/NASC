"""Extension point of the chat pipeline.

A capability is one feature of the conversation (registered patients, and future
ones). Every capability inherits from Capability and is registered in
app.capabilities. The pipeline core never knows what a capability is about: on each
turn it loads one instance per registered capability and calls its methods, in this
order:

1. load: authoritative data for the turn (database, state of the last reply, and
   the capabilities loaded before it, in registration order).
2. interpretation_fields / draft_fields: extra output the models must produce.
3. payload: what each model sees.
4. decide: code rules on the interpretation (reject it, or correct it).
5. check: code rules on the responder's draft (reject it).
6. finish: final message composed by code, state saved for the next turn.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Self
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


@dataclass(frozen=True)
class Decision:
    """Result of the code rules on an interpretation."""

    interpretation: Interpretation
    """The interpretation, possibly corrected by code."""
    issues: list[str] = field(default_factory=list)
    """Reasons to reject it; any issue makes the interpreter try again."""


@dataclass(frozen=True)
class Outcome:
    """What code adds to a reply before it is reviewed and sent."""

    message: str
    """The final message, possibly with text composed by code (e.g. option lists)."""
    state: dict[str, Any] | None = None
    """Saved with the approved reply and handed back to load on the next turn."""
    response_type: str | None = None


class Capability(ABC):
    """One feature of the conversation, loaded once per turn."""

    name: ClassVar[str]
    prompts: ClassVar[Prompts]
    intents: ClassVar[tuple[str, ...]] = ()

    @classmethod
    @abstractmethod
    async def load(
        cls,
        db: AsyncSession,
        user_id: UUID,
        state: dict[str, Any] | None,
        loaded: list["Capability"],
    ) -> Self:
        """Load authoritative data for this turn, with the state of the last reply.

        loaded holds the capabilities registered before this one, already loaded for
        this turn, so their data can be reused instead of loaded again."""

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

    @abstractmethod
    def decide(
        self, interpretation: Interpretation, context: "PipelineContext"
    ) -> Decision:
        """Apply the code rules to the interpretation: reject it or correct it."""

    def check(self, draft: DraftResponse, interpretation: Interpretation) -> list[str]:
        """Reasons to reject the responder's draft."""
        return []

    def finish(
        self, message: str, draft: DraftResponse, interpretation: Interpretation
    ) -> Outcome:
        """Compose the final message and the state to save."""
        return Outcome(message)


def capability_rules(capabilities: tuple[type[Capability], ...], stage: Stage) -> str:
    rules = ""
    for capability in capabilities:
        prompts = capability.prompts
        rules += f"\n\n[{capability.name}]\n{prompts.shared}{getattr(prompts, stage)}"
    return rules
