"""Registered-patients capability: keeps every conversation about patients grounded
in the database."""

from typing import Any, Literal, Self
from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.capabilities.patients.prompts import PROMPTS
from app.capabilities.patients.records import RegisteredPatients, list_patients
from app.capabilities.patients.rules import (
    Change,
    PatientReference,
    PatientRules,
    PatientSelection,
)
from app.pipeline.capability import Capability, Decision, Outcome, Stage
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import DraftResponse, Interpretation

PATIENTS_INFO = "patients_info"


class PatientsCapability(Capability):
    name = "registered_patients"
    prompts = PROMPTS
    intents = (PATIENTS_INFO,)

    def __init__(
        self, patients: RegisteredPatients, pending_refs: list[str] | None = None
    ) -> None:
        self.patients = patients
        self.pending_refs = pending_refs or []
        """Options presented in the previous reply, in presented order."""
        self.rules = PatientRules(patients, self.pending_refs)

    @classmethod
    async def load(
        cls,
        db: AsyncSession,
        user_id: UUID,
        state: dict[str, Any] | None,
        loaded: list[Capability],
    ) -> Self:
        patients = await list_patients(db, user_id)
        pending = []
        for patient_id in (state or {}).get("pending", []):
            ref = patients.ref_of(UUID(patient_id))
            if ref is not None:
                pending.append(ref)
        return cls(patients, pending)

    def _ref_type(self) -> Any:
        refs = self.patients.refs
        return Literal[tuple(refs)] if refs else str  # type: ignore[valid-type]

    def interpretation_fields(self) -> dict[str, Any]:
        return {
            "patient_reference": (PatientReference, ...),
            "patient_refs": (list[self._ref_type()], Field(default_factory=list)),
        }

    def draft_fields(self) -> dict[str, Any]:
        return {
            "mentioned_patient_refs": (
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
            and PatientSelection.of(interpretation).patient_reference
            == PatientReference.AMBIGUOUS
        ):
            # Clarifications must not name candidates: the model never sees them.
            payload["registered_patients"] = (
                "withheld: ask which child the user means without naming any"
            )
            candidate_count = len(PatientSelection.of(interpretation).patient_refs)
            payload["interpretation"] = {
                "intent": interpretation.intent,
                "patient_reference": PatientReference.AMBIGUOUS,
                "candidate_count": candidate_count,
                "clarification": (
                    "ask the user to confirm the one child shown; do not mention "
                    "other children or ask to choose among several"
                    if candidate_count == 1
                    else "ask the user to choose one of the children shown by number"
                ),
            }
            payload["prior_attempts"] = [
                {"issues": [self.patients.redact(i) for i in attempt["issues"]]}
                for attempt in payload.get("prior_attempts", [])
            ]
            return
        payload["registered_patients"] = [
            record.model_dump(mode="json") for record in self.patients.records
        ]

    def decide(
        self, interpretation: Interpretation, context: PipelineContext
    ) -> Decision:
        issues = self.rules.selection_issues(PatientSelection.of(interpretation))
        if issues:
            return Decision(interpretation, issues)
        return Decision(self._refine(interpretation, context))

    def _refine(
        self, interpretation: Interpretation, context: PipelineContext
    ) -> Interpretation:
        option = self.rules.resolve_option(context.message)
        if option is not None:
            interpretation = self._apply(interpretation, option, PATIENTS_INFO)
        evidence = self.rules.require_evidence(
            PatientSelection.of(interpretation), context.message, context.history
        )
        if evidence is not None:
            interpretation = self._apply(interpretation, evidence)
        only_patient = self.rules.single_patient(PatientSelection.of(interpretation))
        if only_patient is not None:
            interpretation = self._apply(interpretation, only_patient)
        ordered = self.rules.registry_order(PatientSelection.of(interpretation))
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

    def check(self, draft: DraftResponse, interpretation: Interpretation) -> list[str]:
        return self.rules.check_mentions(
            draft.message, self._mentioned(draft), PatientSelection.of(interpretation)
        )

    def finish(
        self, message: str, draft: DraftResponse, interpretation: Interpretation
    ) -> Outcome:
        message = self.rules.render_options(
            message, PatientSelection.of(interpretation)
        )
        presented = self._presented(interpretation)
        state = None
        if presented:
            state = {"pending": [str(self.patients.ids[ref]) for ref in presented]}
        mentioned = self.rules.mentioned_refs(draft.message, self._mentioned(draft))
        response_type = None
        if mentioned or presented:
            response_type = "patient_context"
        return Outcome(message, state, response_type)

    @staticmethod
    def _mentioned(draft: DraftResponse) -> list[str]:
        return list(getattr(draft, "mentioned_patient_refs", []))

    @staticmethod
    def _presented(interpretation: Interpretation) -> list[str]:
        selection = PatientSelection.of(interpretation)
        if selection.patient_reference == PatientReference.AMBIGUOUS:
            return selection.patient_refs
        return []
