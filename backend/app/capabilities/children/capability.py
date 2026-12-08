"""Registered-children capability: the pipeline hooks that keep every conversation
about children grounded in the database."""

from typing import Any, Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.capabilities.children.prompts import PROMPTS
from app.capabilities.children.records import RegisteredChildren, list_children
from app.capabilities.children.rules import (
    Change,
    ChildReference,
    ChildSelection,
    check_mentions,
    check_selection,
    mentioned_refs,
    registry_order,
    render_options,
    require_child_evidence,
    resolve_option_selection,
    single_child,
)
from app.pipeline.capability import CapabilityTurn, Prompts, Stage
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import DraftResponse, Interpretation

NAME = "registered_children"
CHILDREN_INFO = "children_info"


class ChildrenTurn(CapabilityTurn):
    name = NAME
    intents = (CHILDREN_INFO,)

    def __init__(
        self, children: RegisteredChildren, pending_refs: list[str] | None = None
    ) -> None:
        self.children = children
        self.pending_refs = pending_refs or []
        """Options presented in the previous reply, in presented order."""

    def _ref_type(self) -> Any:
        refs = self.children.refs
        return Literal[tuple(refs)] if refs else str  # type: ignore[valid-type]

    def interpretation_fields(self) -> dict[str, Any]:
        return {
            "child_reference": (ChildReference, ...),
            "child_refs": (list[self._ref_type()], Field(default_factory=list)),
        }

    def draft_fields(self) -> dict[str, Any]:
        return {
            "mentioned_child_refs": (
                list[self._ref_type()],
                Field(default_factory=list),
            )
        }

    def payload(
        self,
        stage: Stage,
        payload: dict[str, Any],
        interpretation: Interpretation | None,
    ) -> None:
        payload["pending_clarification"] = [
            {"option": number, "ref": ref}
            for number, ref in enumerate(self.pending_refs, start=1)
        ] or None
        if (
            stage == "responder"
            and interpretation is not None
            and ChildSelection.of(interpretation).child_reference
            == ChildReference.AMBIGUOUS
        ):
            # Clarifications must not name candidates: the model never sees them.
            payload["registered_children"] = (
                "withheld: ask which child the user means without naming any"
            )
            candidate_count = len(ChildSelection.of(interpretation).child_refs)
            payload["interpretation"] = {
                "intent": interpretation.intent,
                "child_reference": ChildReference.AMBIGUOUS,
                "candidate_count": candidate_count,
                "clarification": (
                    "ask the user to confirm the one child shown; do not mention "
                    "other children or ask to choose among several"
                    if candidate_count == 1
                    else "ask the user to choose one of the children shown by number"
                ),
            }
            payload["prior_attempts"] = [
                {"issues": [self.children.redact(i) for i in attempt["issues"]]}
                for attempt in payload.get("prior_attempts", [])
            ]
            return
        payload["registered_children"] = [
            record.model_dump(mode="json") for record in self.children.records
        ]

    def check_interpretation(self, interpretation: Interpretation) -> list[str]:
        return check_selection(ChildSelection.of(interpretation), self.children)

    def refine(
        self, interpretation: Interpretation, context: PipelineContext
    ) -> Interpretation:
        option = resolve_option_selection(
            context.message, self.pending_refs, self.children
        )
        if option is not None:
            interpretation = self._apply(interpretation, option, CHILDREN_INFO)
        evidence = require_child_evidence(
            ChildSelection.of(interpretation),
            context.message,
            context.history,
            self.pending_refs,
            self.children,
        )
        if evidence is not None:
            interpretation = self._apply(interpretation, evidence)
        only_child = single_child(ChildSelection.of(interpretation), self.children)
        if only_child is not None:
            interpretation = self._apply(interpretation, only_child)
        ordered = registry_order(ChildSelection.of(interpretation), self.children)
        return interpretation.model_copy(update=ordered.fields())

    @staticmethod
    def _apply(
        interpretation: Interpretation, change: Change, intent: str | None = None
    ) -> Interpretation:
        assert change is not None
        selection, reason = change
        update: dict[str, Any] = selection.fields() | {
            "reasoning": f"{interpretation.reasoning} [Application rule: {reason}. "
            "This is correct and final.]"
        }
        if intent is not None:
            update["intent"] = intent
        return interpretation.model_copy(update=update)

    def check_draft(
        self, draft: DraftResponse, interpretation: Interpretation
    ) -> list[str]:
        return check_mentions(
            draft.message,
            self._mentioned(draft),
            ChildSelection.of(interpretation),
            self.children,
        )

    def render(self, message: str, interpretation: Interpretation) -> str:
        return render_options(message, ChildSelection.of(interpretation), self.children)

    def state(
        self, interpretation: Interpretation, draft: DraftResponse
    ) -> dict[str, Any] | None:
        presented = self._presented(interpretation)
        if not presented:
            return None
        return {"pending": [str(self.children.ids[ref]) for ref in presented]}

    def response_type(
        self, interpretation: Interpretation, draft: DraftResponse
    ) -> str | None:
        mentioned = mentioned_refs(draft.message, self._mentioned(draft), self.children)
        if mentioned or self._presented(interpretation):
            return "child_context"
        return None

    @staticmethod
    def _mentioned(draft: DraftResponse) -> list[str]:
        return list(getattr(draft, "mentioned_child_refs", []))

    @staticmethod
    def _presented(interpretation: Interpretation) -> list[str]:
        selection = ChildSelection.of(interpretation)
        if selection.child_reference == ChildReference.AMBIGUOUS:
            return selection.child_refs
        return []


class ChildrenCapability:
    name: str = NAME
    prompts: Prompts = PROMPTS

    async def start_turn(
        self, db: AsyncSession, user_id: UUID, state: dict[str, Any] | None
    ) -> ChildrenTurn:
        children = await list_children(db, user_id)
        pending = [
            ref
            for child_id in (state or {}).get("pending", [])
            if (ref := children.ref_of(UUID(child_id))) is not None
        ]
        return ChildrenTurn(children, pending)


CHILDREN = ChildrenCapability()
