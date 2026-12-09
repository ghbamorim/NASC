"""Registered-patients capability: the pipeline hooks that keep every conversation
about patients grounded in the database."""

from typing import Any, Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.capabilities.patients.prompts import PROMPTS
from app.capabilities.patients.records import RegisteredPatients, list_patients
from app.capabilities.patients.rules import (
    Change,
    PatientReference,
    PatientSelection,
    check_mentions,
    check_selection,
    mentioned_refs,
    registry_order,
    render_options,
    require_patient_evidence,
    resolve_option_selection,
    single_patient,
)
from app.pipeline.capability import CapabilityTurn, Prompts, Stage
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import DraftResponse, Interpretation

NAME = "registered_patients"
PATIENTS_INFO = "patients_info"


class PatientsTurn(CapabilityTurn):
    name = NAME
    intents = (PATIENTS_INFO,)

    def __init__(
        self, patients: RegisteredPatients, pending_refs: list[str] | None = None
    ) -> None:
        self.patients = patients
        self.pending_refs = pending_refs or []
        """Options presented in the previous reply, in presented order."""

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

    def check_interpretation(self, interpretation: Interpretation) -> list[str]:
        return check_selection(PatientSelection.of(interpretation), self.patients)

    def refine(
        self, interpretation: Interpretation, context: PipelineContext
    ) -> Interpretation:
        option = resolve_option_selection(
            context.message, self.pending_refs, self.patients
        )
        if option is not None:
            interpretation = self._apply(interpretation, option, PATIENTS_INFO)
        evidence = require_patient_evidence(
            PatientSelection.of(interpretation),
            context.message,
            context.history,
            self.pending_refs,
            self.patients,
        )
        if evidence is not None:
            interpretation = self._apply(interpretation, evidence)
        only_patient = single_patient(
            PatientSelection.of(interpretation), self.patients
        )
        if only_patient is not None:
            interpretation = self._apply(interpretation, only_patient)
        ordered = registry_order(PatientSelection.of(interpretation), self.patients)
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
            PatientSelection.of(interpretation),
            self.patients,
        )

    def render(self, message: str, interpretation: Interpretation) -> str:
        return render_options(
            message, PatientSelection.of(interpretation), self.patients
        )

    def state(
        self, interpretation: Interpretation, draft: DraftResponse
    ) -> dict[str, Any] | None:
        presented = self._presented(interpretation)
        if not presented:
            return None
        return {"pending": [str(self.patients.ids[ref]) for ref in presented]}

    def response_type(
        self, interpretation: Interpretation, draft: DraftResponse
    ) -> str | None:
        mentioned = mentioned_refs(draft.message, self._mentioned(draft), self.patients)
        if mentioned or self._presented(interpretation):
            return "patient_context"
        return None

    @staticmethod
    def _mentioned(draft: DraftResponse) -> list[str]:
        return list(getattr(draft, "mentioned_patient_refs", []))

    @staticmethod
    def _presented(interpretation: Interpretation) -> list[str]:
        selection = PatientSelection.of(interpretation)
        if selection.patient_reference == PatientReference.AMBIGUOUS:
            return selection.patient_refs
        return []


class PatientsCapability:
    name: str = NAME
    prompts: Prompts = PROMPTS

    async def start_turn(
        self, db: AsyncSession, user_id: UUID, state: dict[str, Any] | None
    ) -> PatientsTurn:
        patients = await list_patients(db, user_id)
        pending = [
            ref
            for patient_id in (state or {}).get("pending", [])
            if (ref := patients.ref_of(UUID(patient_id))) is not None
        ]
        return PatientsTurn(patients, pending)


PATIENTS = PatientsCapability()
