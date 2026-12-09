import json
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart

from app.capabilities.patients.capability import PATIENTS
from app.capabilities.patients.rules import (
    PatientReference,
    PatientSelection,
    allowed_mentions,
    check_mentions,
    check_selection,
    history_text,
    render_options,
)
from app.pipeline import stages
from app.pipeline.capability import CapabilityTurn, Prompts, capability_rules
from app.pipeline.checks import check_identifiers
from app.pipeline.contracts import (
    Assessment,
    DraftResponse,
    Review,
    ReviewDecision,
    draft_type,
)
from app.pipeline.orchestrator import ChatPipeline
from tests.unit.test_patients_capability import (
    FakeInterpreter,
    FakeJudge,
    FakeResponder,
    approve,
    context,
    draft,
    interp,
    make_patients,
    patients_turn,
    reject,
)


def test_capability_turn_defaults_are_no_ops():
    turn = CapabilityTurn()
    interpretation = interp(PatientReference.NONE)
    message = DraftResponse(message="oi")
    payload: dict[str, Any] = {}
    turn.payload("responder", payload, None)

    assert turn.interpretation_fields() == turn.draft_fields() == payload == {}
    assert turn.check_interpretation(interpretation) == []
    assert turn.refine(interpretation, context()) is interpretation
    assert turn.check_draft(message, interpretation) == []
    assert turn.render("oi", interpretation) == "oi"
    assert turn.state(interpretation, message) is None
    assert turn.response_type(interpretation, message) is None


def test_capability_rules_join_prompt_blocks():
    capability = SimpleNamespace(
        name="x",
        prompts=Prompts(shared="S ", interpreter="I", responder="R", judge="J"),
    )
    assert capability_rules((capability,), "judge") == "\n\n[x]\nS J"  # type: ignore[arg-type]


def test_check_identifiers():
    assert check_identifiers(f"id {uuid4()}") == [
        "Message exposes an internal identifier"
    ]
    assert check_identifiers("olá") == []


def test_draft_type_without_fields_is_the_base_draft():
    assert draft_type({}) is DraftResponse


def test_review_decision_must_match_assessments():
    passed = [Assessment(criterion="c", evidence="e", verdict="pass")]
    with pytest.raises(ValueError, match="Approval cannot"):
        Review(assessments=passed, issues=["x"], decision=ReviewDecision.APPROVE)
    with pytest.raises(ValueError, match="Rejection requires"):
        Review(assessments=passed, decision=ReviewDecision.RETRY_RESPONSE)


def test_check_selection_reports_unknown_and_duplicate_refs():
    selection = PatientSelection(
        patient_reference=PatientReference.IDENTIFIED,
        patient_refs=["patient_9", "patient_1", "patient_1"],
    )
    issues = check_selection(selection, make_patients())
    assert issues == [
        "patient_refs not registered: patient_9",
        "patient_refs contains duplicates",
    ]


def test_history_text_skips_non_text_parts():
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content="oi"), UserPromptPart(content=[])])
    ]
    assert history_text(history) == "oi"


def test_mentions_for_group_and_unknown_declarations():
    patients = make_patients()
    everyone = PatientSelection(patient_reference=PatientReference.ALL)
    assert allowed_mentions(everyone, patients) == set(patients.refs)
    issues = check_mentions("Oi", ["patient_9"], everyone, patients)
    assert issues == ["Declared children not registered: patient_9"]


def test_single_option_is_rendered_as_bullet():
    selection = PatientSelection(
        patient_reference=PatientReference.AMBIGUOUS, patient_refs=["patient_1"]
    )
    rendered = render_options("É o Pedro?", selection, make_patients())
    assert rendered == "É o Pedro?\n\n• Pedro Souza (Pepe), 9 anos"


def test_patients_turn_payload_state_and_response_type():
    turn = patients_turn(context())
    identified = interp(PatientReference.IDENTIFIED, ["patient_1"])
    payload: dict[str, Any] = {}
    turn.payload("responder", payload, identified)
    assert [c["ref"] for c in payload["registered_patients"]] == turn.patients.refs
    assert payload["pending_clarification"] is None

    assert turn.state(identified, draft("Oi")) is None
    assert turn.response_type(identified, draft("O Pedro", ["patient_1"])) == (
        "patient_context"
    )
    assert turn.response_type(identified, draft("Oi")) is None


@pytest.mark.anyio
async def test_start_turn_restores_known_pending_patients(db, monkeypatch):
    patients = make_patients()

    async def list_patients(*_: Any) -> Any:
        return patients

    monkeypatch.setattr(
        "app.capabilities.patients.capability.list_patients", list_patients
    )
    state = {"pending": [str(patients.ids["patient_2"]), str(uuid4())]}
    turn = await PATIENTS.start_turn(db, uuid4(), state)
    assert turn.pending_refs == ["patient_2"]
    assert (await PATIENTS.start_turn(db, uuid4(), None)).pending_refs == []


def test_pipeline_requires_positive_attempts():
    with pytest.raises(ValueError):
        ChatPipeline(max_attempts=0)


@pytest.mark.anyio
async def test_pipeline_rejects_invalid_interpretation_and_retries_response():
    interpreter = FakeInterpreter(
        interp(PatientReference.IDENTIFIED, []), interp(PatientReference.NONE)
    )
    pipeline = ChatPipeline(
        interpreter,
        FakeResponder(draft("Olá"), draft("Olá!")),
        FakeJudge(reject(ReviewDecision.RETRY_RESPONSE), approve()),
        max_attempts=3,
    )
    result = await pipeline.run(context())
    assert result.approved and result.message == "Olá!"
    assert interpreter.calls == 2


# LLM stages


class FakeAgent:
    def __init__(self, output: Any) -> None:
        self.output = output
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    async def run(self, prompt: Any, **kwargs: Any) -> Any:
        self.calls.append((prompt, kwargs))
        return SimpleNamespace(
            output=self.output, response=SimpleNamespace(model_name="fake")
        )


@pytest.mark.anyio
async def test_llm_stages_send_payloads_built_by_code(monkeypatch):
    ctx = context("Oi")
    interpretation = interp(PatientReference.NONE)
    review = approve()
    agents = {
        "interpreter_agent": FakeAgent(interpretation),
        "responder_agent": FakeAgent(draft("Olá")),
        "judge_agent": FakeAgent(review),
    }
    for name, agent in agents.items():
        monkeypatch.setattr(stages, name, agent)

    assert await stages.LLMInterpreter().interpret(ctx, []) is interpretation
    assert (await stages.LLMResponder().respond(ctx, interpretation, [])).message == (
        "Olá"
    )
    assert await stages.LLMJudge().review(ctx, interpretation, "Olá") is review

    prompt, kwargs = agents["judge_agent"].calls[0]
    payload = json.loads(prompt)
    assert payload["original_message"] == "Oi"
    assert payload["final_message"] == "Olá"
    assert kwargs["message_history"] == []
    responder_kwargs = agents["responder_agent"].calls[0][1]
    assert "mentioned_patient_refs" in responder_kwargs["output_type"].model_fields
