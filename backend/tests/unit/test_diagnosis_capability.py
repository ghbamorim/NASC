from datetime import date
from typing import Any
from uuid import uuid4

import pytest

from app.capabilities.diagnosis.capability import DiagnosisCapability
from app.capabilities.diagnosis.rules import (
    DiagnosisData,
    Informed,
    Step,
    merge,
    render_summary,
    written_by_user,
)
from app.capabilities.patients.capability import PatientsCapability
from app.capabilities.patients.records import RegisteredPatients
from app.models.patient import Patient, Sex
from app.models.patient_user import PatientUser
from app.pipeline.capability import Capability
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import DraftResponse, Interpretation
from app.pipeline.stages import build_payload, turn_interpretation_type
from tests.unit.conftest import add_user

TODAY = date(2026, 12, 10)
DRAFT = DraftResponse(message="ok")


def patients(count: int = 1) -> RegisteredPatients:
    people = [
        Patient(id=uuid4(), name="Pedro Souza", nickname="Pepe",
                birth_date=date(2016, 12, 8), sex=Sex.MALE),
        Patient(id=uuid4(), name="Ana Clara Souza", nickname="Aninha",
                birth_date=date(2019, 5, 1), sex=Sex.FEMALE),
    ]  # fmt: skip
    return RegisteredPatients.from_patients(people[:count], today=TODAY)


def turn(
    step: Step | None = None, data: DiagnosisData | None = None, count: int = 1
) -> DiagnosisCapability:
    return DiagnosisCapability(patients(count), step, data, today=TODAY)


def context(diagnosis: DiagnosisCapability, message: str = "oi") -> PipelineContext:
    capabilities = [PatientsCapability(diagnosis.patients), diagnosis]
    return PipelineContext(message=message, history=[], capabilities=capabilities)


def interp(
    diagnosis: DiagnosisCapability,
    intent: str = "register_diagnosis",
    reference: str = "none",
    refs: list[str] | None = None,
    **informed: Any,
) -> Interpretation:
    return turn_interpretation_type(context(diagnosis)).model_validate(
        {
            "reasoning": "test",
            "intent": intent,
            "patient_reference": reference,
            "patient_refs": refs or [],
            **informed,
        }
    )


def refined(
    diagnosis: DiagnosisCapability, message: str, **fields: Any
) -> Interpretation:
    decision = diagnosis.decide(
        interp(diagnosis, **fields), context(diagnosis, message)
    )
    return decision.interpretation


COMPLETE = DiagnosisData(
    patient_ref="patient_1",
    codes=["F84.0", "6A05.2"],
    professional="Dra. Ana, neuropediatra",
    diagnosed_on=date(2024, 3, 10),
)


def test_missing_and_merge():
    assert DiagnosisData().missing == ["patient", "codes", "professional", "date"]
    assert COMPLETE.missing == []
    informed = Informed(
        diagnosis_codes=["f84. 0", "6A05.2"], diagnosis_professional=" Dra. Ana "
    )
    data, rejected = merge(DiagnosisData(codes=["F84.0"]), informed, None, TODAY)
    assert (data.codes, data.professional, rejected) == (
        ["F84.0", "6A05.2"],
        "Dra. Ana",
        [],
    )
    future = Informed(diagnosis_date=date(2027, 1, 1))
    data, rejected = merge(DiagnosisData(), future, "patient_1", TODAY)
    assert (data.diagnosed_on, data.patient_ref, rejected) == (
        None,
        "patient_1",
        ["date"],
    )


def test_only_data_written_by_the_user_is_kept():
    informed = Informed(
        diagnosis_codes=["F84.0", "6A02.Z"],
        diagnosis_professional="neuropediatra",
        diagnosis_date=date(2024, 3, 10),
    )
    kept = written_by_user(informed, "Foi o f84.0, com a Neuropediatra, em 10/03/2024")
    assert kept.diagnosis_codes == ["F84.0"]
    assert kept.diagnosis_professional == "neuropediatra"
    assert kept.diagnosis_date == date(2024, 3, 10)
    dropped = written_by_user(informed, "Quero registrar um diagnóstico")
    assert dropped.diagnosis_codes == []
    assert dropped.diagnosis_professional is None
    assert dropped.diagnosis_date is None
    # The date is kept only when the message states that full date.
    assert written_by_user(informed, "foi em março").diagnosis_date is None


@pytest.mark.parametrize(
    ("message", "kept"),
    [
        ("em 10/03/2024", True),
        ("em 10/3/24", True),
        ("no dia 10 de março de 2024", True),
        ("em 2024-03-10", True),
        ("Quero registrar o F84.0", False),  # CID digits are not a date
        ("em março de 2024", False),  # no day
        ("no dia 10/03", False),  # no year
        ("em 11/03/2024", False),  # another day
        ("ontem", False),
    ],
)
def test_date_is_kept_only_when_written(message, kept):
    informed = Informed(diagnosis_date=date(2024, 3, 10))
    result = written_by_user(informed, message).diagnosis_date
    assert (result == date(2024, 3, 10)) is kept


def test_summary_is_a_table_of_the_informed_data():
    assert render_summary(COMPLETE, "Pedro Souza") == (
        "```\n"
        "Campo         Valor\n"
        "------------  -----\n"
        "Paciente      Pedro Souza\n"
        "CID           F84.0, 6A05.2\n"
        "Profissional  Dra. Ana, neuropediatra\n"
        "Data          10/03/2024\n"
        "```"
    )


def test_other_intents_do_not_start_the_flow():
    diagnosis = turn()
    general = refined(diagnosis, "Oi", intent="caregiver_support")
    assert diagnosis.progress(general) is None
    assert diagnosis.finish("Oi", DRAFT, general).state is None
    assert diagnosis.finish("Oi", DRAFT, general).response_type is None
    assert diagnosis.finish("Oi", DRAFT, general).message == "Oi"
    assert '"diagnosis":' not in build_payload(context(diagnosis), "responder", general)


def test_intent_is_confirmed_before_collecting():
    diagnosis = turn()
    message = "Quero registrar o diagnóstico F84.0 do Pedro"
    first = refined(diagnosis, message, diagnosis_codes=["F84.0"])
    progress = diagnosis.progress(first)
    assert progress is not None and progress.status == "confirm_intent"
    assert progress.data.codes == ["F84.0"]
    # The only patient is the patient, and may be named in the reply.
    assert first.patient_reference == "identified"  # type: ignore[attr-defined]
    state = diagnosis.finish("Oi", DRAFT, first).state
    assert state == {
        "step": "confirm",
        "data": {"patient_ref": str(diagnosis.patients.ids["patient_1"]),
                 "codes": ["F84.0"]},
    }  # fmt: skip
    assert diagnosis.finish("Oi", DRAFT, first).response_type == "diagnosis_proposal"
    payload: dict[str, Any] = {}
    diagnosis.payload("responder", payload, first)
    assert payload["diagnosis"] == {
        "status": "confirm_intent",
        "collected": {"patient_ref": "patient_1", "codes": ["F84.0"],
                      "patient": "Pedro Souza"},
        "missing": ["professional", "date"],
        "rejected": [],
    }  # fmt: skip


def test_declining_the_confirmation_cancels():
    diagnosis = turn(Step.CONFIRM, DiagnosisData(codes=["F84.0"]))
    declined = refined(diagnosis, "Não, deixa pra lá", diagnosis_answer="no")
    progress = diagnosis.progress(declined)
    assert progress is not None and progress.status == "cancelled"
    assert diagnosis.finish("Oi", DRAFT, declined).state is None
    other = refined(diagnosis, "Como ajudo ele a dormir?", intent="caregiver_support")
    assert diagnosis.progress(other).status == "cancelled"  # type: ignore[union-attr]


def test_collecting_asks_for_missing_data_until_the_summary():
    diagnosis = turn(Step.CONFIRM, DiagnosisData(codes=["F84.0"]), count=2)
    yes = refined(diagnosis, "Sim, é da Aninha", diagnosis_answer="yes",
                  reference="identified", refs=["patient_2"])  # fmt: skip
    progress = diagnosis.progress(yes)
    assert progress is not None and progress.status == "collecting"
    assert progress.data.missing == ["professional", "date"]
    state = diagnosis.finish("Oi", DRAFT, yes).state
    assert state is not None and state["step"] == "collect"

    collecting = turn(Step.COLLECT, progress.data, count=2)
    message = "Foi a neuropediatra, em 10/03/2024"
    done = refined(collecting, message, intent="caregiver_support",
                   diagnosis_professional="neuropediatra",
                   diagnosis_date="2024-03-10")  # fmt: skip
    assert collecting.progress(done).status == "summary"  # type: ignore[union-attr]
    assert collecting.finish("Oi", DRAFT, done).state is None
    assert collecting.finish("Confira:", DRAFT, done).message.startswith(
        "Confira:\n\n```\nCampo"
    )
    assert "Ana Clara Souza" in collecting.finish("Confira:", DRAFT, done).message

    gave_up = refined(collecting, "Desisto", diagnosis_answer="no")
    assert collecting.progress(gave_up).status == "cancelled"  # type: ignore[union-attr]


def test_patient_is_not_guessed_among_several():
    diagnosis = turn(Step.COLLECT, count=2)
    several = refined(diagnosis, "É dos dois", reference="identified",
                      refs=["patient_1", "patient_2"])  # fmt: skip
    assert diagnosis.progress(several).data.patient_ref is None  # type: ignore[union-attr]
    unnamed = refined(diagnosis, "F84.0", diagnosis_codes=["F84.0"])
    assert diagnosis.progress(unnamed).data.patient_ref is None  # type: ignore[union-attr]
    assert unnamed.patient_reference == "none"  # type: ignore[attr-defined]
    assert diagnosis.finish("Oi", DRAFT, unnamed).state == {
        "step": "collect",
        "data": {"codes": ["F84.0"]},
    }


def test_interpreter_payload_carries_the_pending_step():
    diagnosis = turn(Step.COLLECT, DiagnosisData(patient_ref="patient_1"))
    payload: dict[str, Any] = {}
    diagnosis.payload("interpreter", payload, None)
    assert payload["diagnosis"] == {
        "asked": "collect",
        "collected": {"patient_ref": "patient_1", "patient": "Pedro Souza"},
    }
    idle: dict[str, Any] = {}
    turn().payload("interpreter", idle, None)
    assert idle == {}


@pytest.mark.anyio
async def test_load_restores_only_linked_patients(db):
    user = await add_user(db)
    pedro = Patient(name="Pedro Souza", birth_date=date(2016, 12, 8))
    db.add(pedro)
    await db.flush()
    db.add(PatientUser(patient_id=pedro.id, user_id=user.id, relationship="child"))
    await db.flush()
    loaded: list[Capability] = [await PatientsCapability.load(db, user.id, None, [])]

    assert (await DiagnosisCapability.load(db, user.id, None, loaded)).step is None
    no_patient = {"step": "confirm", "data": {"codes": ["F84.0"]}}
    resumed = await DiagnosisCapability.load(db, user.id, no_patient, loaded)
    assert resumed.data.codes == ["F84.0"]
    state = {
        "step": "collect",
        "data": {"patient_ref": str(pedro.id), "codes": ["F84.0"]},
    }
    restored = await DiagnosisCapability.load(db, user.id, state, loaded)
    assert restored.step == Step.COLLECT
    assert restored.data.patient_ref == "patient_1"
    assert restored.data.codes == ["F84.0"]
    state["data"]["patient_ref"] = str(uuid4())
    unlinked = await DiagnosisCapability.load(db, user.id, state, loaded)
    assert unlinked.data.patient_ref is None


@pytest.mark.anyio
async def test_load_requires_the_patients_capability_first(db):
    with pytest.raises(RuntimeError, match="PatientsCapability"):
        await DiagnosisCapability.load(db, uuid4(), None, [turn()])
