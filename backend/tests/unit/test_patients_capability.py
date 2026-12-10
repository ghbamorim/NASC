from datetime import date
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelRequest, UserPromptPart

from app.capabilities.patients.capability import PatientsCapability
from app.capabilities.patients.records import RegisteredPatients, list_patients
from app.capabilities.patients.rules import PatientReference, PatientSelection
from app.models.patient import Patient, Sex
from app.models.patient_user import PatientRelationship, PatientUser
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import (
    Assessment,
    DraftResponse,
    Interpretation,
    Review,
    ReviewDecision,
)
from app.pipeline.orchestrator import FALLBACK_MESSAGE, ChatPipeline
from app.pipeline.stages import turn_draft_type, turn_interpretation_type
from tests.unit.conftest import add_user

TODAY = date(2026, 12, 7)


def make_patients() -> RegisteredPatients:
    return RegisteredPatients.from_patients(
        [
            Patient(id=uuid4(), name="Ana Clara Souza", nickname="Aninha",
                  birth_date=date(2019, 5, 1), sex=Sex.FEMALE),
            Patient(id=uuid4(), name="Ana Beatriz Souza", nickname=None,
                  birth_date=date(2021, 1, 10), sex=Sex.FEMALE),
            Patient(id=uuid4(), name="Pedro Souza", nickname="Pepe",
                  birth_date=date(2016, 12, 8), sex=Sex.MALE),
        ],
        today=TODAY,
    )  # fmt: skip


def context(
    message: str = "oi",
    pending_refs: list[str] | None = None,
    patients: RegisteredPatients | None = None,
) -> PipelineContext:
    capability = PatientsCapability(patients or make_patients(), pending_refs)
    return PipelineContext(message=message, history=[], capabilities=[capability])


def patients_capability(ctx: PipelineContext) -> PatientsCapability:
    capability = ctx.capabilities[0]
    assert isinstance(capability, PatientsCapability)
    return capability


def interp(
    reference: PatientReference,
    refs: list[str] | None = None,
    ctx: PipelineContext | None = None,
) -> Interpretation:
    return turn_interpretation_type(ctx or context()).model_validate(
        {
            "reasoning": "test",
            "intent": "caregiver_support",
            "patient_reference": reference,
            "patient_refs": refs or [],
        }
    )


def draft(message: str, mentioned: list[str] | None = None) -> DraftResponse:
    return turn_draft_type(context()).model_validate(
        {"message": message, "mentioned_patient_refs": mentioned or []}
    )


def selection(interpretation: Interpretation) -> PatientSelection:
    return PatientSelection.of(interpretation)


def approve() -> Review:
    return Review(
        assessments=[Assessment(criterion="all", evidence="ok", verdict="pass")],
        decision=ReviewDecision.APPROVE,
    )


def reject(decision: ReviewDecision) -> Review:
    return Review(
        assessments=[Assessment(criterion="x", evidence="bad", verdict="fail")],
        issues=["bad"],
        decision=decision,
    )


def test_registered_patients_order_refs_and_age():
    patients = make_patients()
    assert [r.name for r in patients.records] == [
        "Pedro Souza",
        "Ana Clara Souza",
        "Ana Beatriz Souza",
    ]
    assert patients.refs == ["patient_1", "patient_2", "patient_3"]
    assert patients.get("patient_1").age == 9


def test_named_in_requires_unique_first_name():
    patients = make_patients()
    assert patients.named_in("O Pedro está bem") == {"patient_1"}
    assert patients.named_in("a aninha chorou") == {"patient_2"}
    assert patients.named_in("A Ana dormiu") == set()
    assert patients.named_in("Ana Beatriz dormiu") == {"patient_3"}


def test_named_in_prefers_longest_overlapping_name():
    patients = RegisteredPatients.from_patients(
        [
            Patient(id=uuid4(), name="Criança Teste 7A", nickname="Alex Teste",
                  birth_date=date(2020, 5, 10), sex=Sex.FEMALE),
            Patient(id=uuid4(), name="Criança Teste 7B", nickname="Alex Teste 2",
                  birth_date=date(2021, 8, 15), sex=Sex.MALE),
        ],
        today=TODAY,
    )  # fmt: skip
    assert patients.named_in("Sobre a Criança Teste 7B (Alex Teste 2)") == {"patient_2"}
    assert patients.named_in("O Alex Teste 2 dormiu") == {"patient_2"}
    assert patients.named_in("O Alex Teste dormiu") == {"patient_1"}


def test_interpretation_type_rejects_unknown_ref_and_intent():
    model = turn_interpretation_type(context())
    with pytest.raises(ValueError):
        model.model_validate(
            {"reasoning": "x", "intent": "caregiver_support",
             "patient_reference": "identified", "patient_refs": ["patient_9"]}
        )  # fmt: skip
    with pytest.raises(ValueError):
        model.model_validate(
            {"reasoning": "x", "intent": "unknown", "patient_reference": "none"}
        )


@pytest.mark.parametrize(
    ("reference", "refs", "ok"),
    [
        (PatientReference.IDENTIFIED, ["patient_1"], True),
        (PatientReference.IDENTIFIED, [], False),
        (PatientReference.AMBIGUOUS, ["patient_2", "patient_3"], True),
        (PatientReference.NONE, ["patient_1"], False),
    ],
)
def test_decide_rejects_invalid_selection(reference, refs, ok):
    capability = patients_capability(context())
    assert (capability.decide(interp(reference, refs), context()).issues == []) is ok


def test_check_blocks_undeclared_and_unrelated_patients():
    capability = patients_capability(context())
    identified = interp(PatientReference.IDENTIFIED, ["patient_1"])
    assert capability.check(draft("O Pedro vai bem.", ["patient_1"]), identified) == []
    assert capability.check(draft("O Pedro vai bem."), identified) == []
    assert capability.check(draft("A Aninha vai bem."), identified)
    assert capability.check(
        draft("Pedro e Aninha", ["patient_1", "patient_2"]), identified
    )
    assert capability.check(draft("Veja patient_1"), interp(PatientReference.NONE))


def test_clarification_is_rendered_by_code_in_order():
    capability = patients_capability(context())
    ambiguous = interp(PatientReference.AMBIGUOUS, ["patient_3", "patient_2"])
    message = draft("De qual criança você fala?")
    assert capability.check(message, ambiguous) == []
    assert capability.finish(message.message, message, ambiguous).message == (
        "De qual criança você fala?\n\n"
        "1. Ana Beatriz Souza, 5 anos\n"
        "2. Ana Clara Souza (Aninha), 7 anos"
    )


def test_responder_payload_withholds_patients_in_clarification():
    capability = patients_capability(context())
    payload: dict[str, Any] = {
        "prior_attempts": [{"issues": ["Pedro Souza named"], "message": "Pedro"}]
    }
    capability.payload(
        "responder", payload, interp(PatientReference.AMBIGUOUS, ["patient_1"])
    )
    assert isinstance(payload["registered_patients"], str)
    assert payload["interpretation"]["candidate_count"] == 1
    assert payload["prior_attempts"] == [{"issues": ["[criança] named"]}]


@pytest.mark.parametrize(
    ("message", "pending", "expected"),
    [
        ("Meu filho não quer ir à escola", [], PatientReference.AMBIGUOUS),
        ("O Pepe não quer ir à escola", [], PatientReference.IDENTIFIED),
        ("Ela está bem?", ["patient_1", "patient_2"], PatientReference.IDENTIFIED),
    ],
)
def test_identified_patient_requires_evidence(message, pending, expected):
    ctx = context(message, pending)
    result = (
        patients_capability(ctx)
        .decide(interp(PatientReference.IDENTIFIED, ["patient_1"], ctx), ctx)
        .interpretation
    )
    assert selection(result).patient_reference == expected
    assert selection(result).patient_refs == ["patient_1"]


def test_identified_patient_named_in_history_is_kept():
    ctx = context("Ele melhorou")
    ctx.history = [ModelRequest(parts=[UserPromptPart(content="O Pedro chorou")])]
    result = (
        patients_capability(ctx)
        .decide(interp(PatientReference.IDENTIFIED, ["patient_1"], ctx), ctx)
        .interpretation
    )
    assert selection(result).patient_reference == PatientReference.IDENTIFIED


@pytest.mark.parametrize(
    ("message", "pending", "reference", "refs"),
    [
        (
            "número 2",
            ["patient_2", "patient_3"],
            PatientReference.IDENTIFIED,
            ["patient_3"],
        ),
        (
            "a primeira",
            ["patient_2", "patient_3"],
            PatientReference.IDENTIFIED,
            ["patient_2"],
        ),
        (
            "número 3",
            ["patient_2", "patient_3"],
            PatientReference.AMBIGUOUS,
            ["patient_2", "patient_3"],
        ),
        ("3", [], PatientReference.AMBIGUOUS, ["patient_1", "patient_2", "patient_3"]),
        ("O Pepe tem 9 anos?", [], PatientReference.IDENTIFIED, ["patient_1"]),
    ],
)
def test_option_selection_uses_presented_options(message, pending, reference, refs):
    ctx = context(message, pending)
    result = (
        patients_capability(ctx)
        .decide(interp(PatientReference.IDENTIFIED, ["patient_1"], ctx), ctx)
        .interpretation
    )
    assert selection(result).patient_reference == reference
    assert selection(result).patient_refs == refs


def only_benicio() -> RegisteredPatients:
    return RegisteredPatients.from_patients(
        [Patient(id=uuid4(), name="Benício", nickname="Benício",
               birth_date=date(2020, 5, 1), sex=Sex.MALE)],
        today=TODAY,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("message", "reference"),
    [
        ("quantos filhos meus você tem registrados aí?", PatientReference.AMBIGUOUS),
        ("Meu filho não quer ir à escola", PatientReference.IDENTIFIED),
    ],
)
def test_single_patient_never_needs_confirmation(message, reference):
    ctx = context(message, patients=only_benicio())
    result = (
        patients_capability(ctx)
        .decide(interp(reference, ["patient_1"], ctx), ctx)
        .interpretation
    )
    assert selection(result).patient_reference == PatientReference.IDENTIFIED
    assert selection(result).patient_refs == ["patient_1"]


def test_nickname_equal_to_name_is_not_repeated():
    assert only_benicio().describe("patient_1") == "Benício, 6 anos"


class FakeInterpreter:
    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = 0

    async def interpret(self, context, prior_attempts):
        self.calls += 1
        return self.outputs.pop(0)


class FakeResponder:
    def __init__(self, *outputs):
        self.outputs = list(outputs)

    async def respond(self, context, interpretation, prior_attempts):
        return self.outputs.pop(0)


class FakeJudge:
    def __init__(self, *outputs):
        self.outputs = list(outputs)

    async def review(self, context, interpretation, message):
        return self.outputs.pop(0)


@pytest.mark.anyio
async def test_pipeline_saves_clarification_state_in_registry_order():
    ctx = context()
    ids = patients_capability(ctx).patients.ids
    pipeline = ChatPipeline(
        FakeInterpreter(interp(PatientReference.AMBIGUOUS, ["patient_3", "patient_2"])),
        FakeResponder(draft("Qual delas?")),
        FakeJudge(approve()),
    )
    result = await pipeline.run(ctx)
    assert result.approved
    assert result.response_type == "patient_context"
    assert result.state == {
        "registered_patients": {
            "pending": [str(ids["patient_2"]), str(ids["patient_3"])]
        }
    }


@pytest.mark.anyio
async def test_pipeline_retries_interpretation_after_judge():
    interpreter = FakeInterpreter(
        interp(PatientReference.IDENTIFIED, ["patient_2"]),
        interp(PatientReference.AMBIGUOUS, ["patient_2", "patient_3"]),
    )
    pipeline = ChatPipeline(
        interpreter,
        FakeResponder(draft("A Aninha", ["patient_2"]), draft("Qual delas?")),
        FakeJudge(reject(ReviewDecision.RETRY_INTERPRETATION), approve()),
    )
    result = await pipeline.run(context("A Aninha está cansada"))
    assert result.approved and interpreter.calls == 2


@pytest.mark.anyio
async def test_pipeline_never_sends_unapproved_message():
    pipeline = ChatPipeline(
        FakeInterpreter(interp(PatientReference.NONE)),
        FakeResponder(*[draft("O Pedro")] * 3),
        FakeJudge(),
        max_attempts=3,
    )
    result = await pipeline.run(context())
    assert not result.approved and result.message == FALLBACK_MESSAGE
    assert result.state == {}


@pytest.mark.anyio
async def test_pipeline_without_capabilities_is_generic():
    model = turn_interpretation_type(PipelineContext(message="oi", history=[]))
    pipeline = ChatPipeline(
        FakeInterpreter(model(reasoning="r", intent="caregiver_support")),
        FakeResponder(DraftResponse(message="Olá!")),
        FakeJudge(approve()),
    )
    result = await pipeline.run(PipelineContext(message="oi", history=[]))
    assert result.approved and result.response_type == "general"


def self_and_child() -> RegisteredPatients:
    """The user is Pedro, and Aninha is the user's child."""
    pedro = Patient(
        id=uuid4(),
        name="Pedro Souza",
        nickname="Pepe",
        birth_date=date(2016, 12, 8),
        sex=Sex.MALE,
    )
    aninha = Patient(
        id=uuid4(),
        name="Ana Clara Souza",
        nickname="Aninha",
        birth_date=date(2019, 5, 1),
        sex=Sex.FEMALE,
    )
    return RegisteredPatients.from_patients(
        [pedro, aninha],
        today=TODAY,
        relationships={
            pedro.id: PatientRelationship.SELF,
            aninha.id: PatientRelationship.CHILD,
        },
    )  # fmt: skip


def test_self_patient_needs_no_naming_and_may_be_addressed():
    patients = self_and_child()
    assert patients.self_refs == {"patient_1"}
    assert patients.get("patient_2").relationship == PatientRelationship.CHILD
    assert make_patients().self_refs == set()

    ctx = context("Eu não consigo dormir", patients=patients)
    capability = patients_capability(ctx)
    myself = capability.decide(
        interp(PatientReference.IDENTIFIED, ["patient_1"], ctx), ctx
    ).interpretation
    assert selection(myself).patient_reference == PatientReference.IDENTIFIED
    child = capability.decide(
        interp(PatientReference.IDENTIFIED, ["patient_2"], ctx), ctx
    ).interpretation
    assert selection(child).patient_reference == PatientReference.AMBIGUOUS

    # Addressing the user by name is always allowed; naming the child is not.
    general = interp(PatientReference.NONE, ctx=ctx)
    assert capability.check(draft("Pedro, tente uma rotina."), general) == []
    assert capability.check(draft("A Aninha vai bem."), general)
    only_child = interp(PatientReference.IDENTIFIED, ["patient_2"], ctx)
    assert capability.check(draft("Pedro, a Aninha vai bem."), only_child) == []


@pytest.mark.anyio
async def test_list_patients_loads_the_users_relationships(db):
    user = await add_user(db)
    own = Patient(name="Pedro Souza", birth_date=date(2016, 12, 8))
    ward = Patient(name="Ana Clara Souza", birth_date=date(2019, 5, 1))
    db.add_all([own, ward])
    await db.flush()
    db.add_all(
        [
            PatientUser(patient_id=own.id, user_id=user.id, relationship="self"),
            PatientUser(patient_id=ward.id, user_id=user.id, relationship="ward"),
        ]
    )
    await db.flush()

    patients = await list_patients(db, user.id)
    assert [(r.name, r.relationship) for r in patients.records] == [
        ("Pedro Souza", PatientRelationship.SELF),
        ("Ana Clara Souza", PatientRelationship.WARD),
    ]
