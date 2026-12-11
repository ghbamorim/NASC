"""Diagnosis proposal capability, first step: confirm that the user wants to register
a diagnosis, collect the data and show a summary. Nothing is recorded."""

from dataclasses import dataclass
from datetime import date
from typing import Any, Self
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.capabilities.diagnosis import rules
from app.capabilities.diagnosis.prompts import PROMPTS
from app.capabilities.diagnosis.rules import (
    Answer,
    DiagnosisData,
    Informed,
    Status,
    Step,
)
from app.capabilities.patients.capability import PatientsCapability
from app.capabilities.patients.records import RegisteredPatients
from app.capabilities.patients.rules import PatientReference
from app.pipeline.capability import Capability, Decision, Outcome, Stage
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import DraftResponse, Interpretation

REGISTER_DIAGNOSIS = "register_diagnosis"


@dataclass(frozen=True)
class Progress:
    status: Status
    data: DiagnosisData
    rejected: list[str]


class DiagnosisCapability(Capability):
    name = "diagnosis"
    prompts = PROMPTS
    intents = (REGISTER_DIAGNOSIS,)

    def __init__(
        self,
        patients: RegisteredPatients,
        step: Step | None = None,
        data: DiagnosisData | None = None,
        today: date | None = None,
    ) -> None:
        self.patients = patients
        self.step = step
        self.data = data or DiagnosisData()
        self.today = today or date.today()

    @classmethod
    async def load(
        cls,
        db: AsyncSession,
        user_id: UUID,
        state: dict[str, Any] | None,
        loaded: list[Capability],
    ) -> Self:
        patients = cls._patients(loaded)
        if not state:
            return cls(patients)
        data = dict(state["data"])
        # The patient is stored by id and must still be linked to the user.
        if "patient_ref" in data:
            data["patient_ref"] = patients.ref_of(UUID(data["patient_ref"]))
        return cls(patients, Step(state["step"]), DiagnosisData(**data))

    @staticmethod
    def _patients(loaded: list[Capability]) -> RegisteredPatients:
        """The patients already loaded by the patients capability for this turn."""
        for capability in loaded:
            if isinstance(capability, PatientsCapability):
                return capability.patients
        raise RuntimeError("PatientsCapability must be registered before diagnosis")

    def interpretation_fields(self) -> dict[str, Any]:
        return {
            name: (field.annotation, field)
            for name, field in Informed.model_fields.items()
        }

    def _patient_ref(self, interpretation: Interpretation) -> str | None:
        """The patient of this message, as resolved by the patients capability."""
        refs = getattr(interpretation, "patient_refs", [])
        if (
            getattr(interpretation, "patient_reference", None)
            == PatientReference.IDENTIFIED
        ):
            return refs[0] if len(refs) == 1 else None
        if len(self.patients.refs) == 1:
            return self.patients.refs[0]
        return None

    def progress(self, interpretation: Interpretation) -> Progress | None:
        """Where the registration stands after this message; None when inactive."""
        informed = Informed.of(interpretation)
        if self.step is None and interpretation.intent != REGISTER_DIAGNOSIS:
            return None
        if self.step == Step.CONFIRM and informed.diagnosis_answer != Answer.YES:
            return Progress(Status.CANCELLED, self.data, [])
        if self.step == Step.COLLECT and informed.diagnosis_answer == Answer.NO:
            return Progress(Status.CANCELLED, self.data, [])
        data, rejected = rules.merge(
            self.data, informed, self._patient_ref(interpretation), self.today
        )
        if self.step is None:
            return Progress(Status.CONFIRM_INTENT, data, rejected)
        if data.missing:
            return Progress(Status.COLLECTING, data, rejected)
        return Progress(Status.SUMMARY, data, rejected)

    def payload(
        self,
        stage: Stage,
        payload: dict[str, Any],
        interpretation: Interpretation | None,
    ) -> None:
        if interpretation is None:
            if self.step is not None:
                payload["diagnosis"] = {
                    "asked": self.step,
                    **self._collected(self.data),
                }
            return
        progress = self.progress(interpretation)
        if progress is not None:
            payload["diagnosis"] = {
                "status": progress.status,
                **self._collected(progress.data),
                "missing": progress.data.missing,
                "rejected": progress.rejected,
            }

    def _collected(self, data: DiagnosisData) -> dict[str, Any]:
        return {
            "collected": data.model_dump(mode="json", exclude_defaults=True)
            | ({"patient": self._name(data)} if data.patient_ref else {})
        }

    def _name(self, data: DiagnosisData) -> str:
        assert data.patient_ref is not None
        return self.patients.get(data.patient_ref).name

    def decide(
        self, interpretation: Interpretation, context: PipelineContext
    ) -> Decision:
        informed = rules.written_by_user(Informed.of(interpretation), context.message)
        interpretation = interpretation.model_copy(
            update=informed.model_dump(exclude={"diagnosis_answer"})
        )
        # A patient kept from earlier turns may be named in the reply.
        progress = self.progress(interpretation)
        if (
            progress is None
            or progress.data.patient_ref is None
            or getattr(interpretation, "patient_reference", None)
            != PatientReference.NONE
        ):
            return Decision(interpretation)
        return Decision(
            interpretation.model_copy(
                update={
                    "patient_reference": PatientReference.IDENTIFIED,
                    "patient_refs": [progress.data.patient_ref],
                }
            )
        )

    def finish(
        self, message: str, draft: DraftResponse, interpretation: Interpretation
    ) -> Outcome:
        progress = self.progress(interpretation)
        if progress is None:
            return Outcome(message)
        if progress.status == Status.SUMMARY:
            summary = rules.render_summary(progress.data, self._name(progress.data))
            message = f"{message.rstrip()}\n\n{summary}"
        return Outcome(message, self._state(progress), "diagnosis_proposal")

    def _state(self, progress: Progress) -> dict[str, Any] | None:
        """Saved while the registration is open; cleared on summary or cancel."""
        if progress.status in (Status.SUMMARY, Status.CANCELLED):
            return None
        step = (
            Step.CONFIRM if progress.status == Status.CONFIRM_INTENT else Step.COLLECT
        )
        data = progress.data.model_dump(mode="json", exclude_defaults=True)
        if progress.data.patient_ref is not None:
            data["patient_ref"] = str(self.patients.ids[progress.data.patient_ref])
        return {"step": step, "data": data}
