from datetime import date
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelRequest, UserPromptPart

from app.capabilities.children.capability import ChildrenTurn
from app.capabilities.children.records import RegisteredChildren
from app.capabilities.children.rules import ChildReference, ChildSelection
from app.models.child import Child, Sex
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

TODAY = date(2026, 12, 7)


def make_children() -> RegisteredChildren:
    return RegisteredChildren.from_children(
        [
            Child(id=uuid4(), name="Ana Clara Souza", nickname="Aninha",
                  birth_date=date(2019, 5, 1), sex=Sex.FEMALE),
            Child(id=uuid4(), name="Ana Beatriz Souza", nickname=None,
                  birth_date=date(2021, 1, 10), sex=Sex.FEMALE),
            Child(id=uuid4(), name="Pedro Souza", nickname="Pepe",
                  birth_date=date(2016, 12, 8), sex=Sex.MALE),
        ],
        today=TODAY,
    )  # fmt: skip


def context(
    message: str = "oi",
    pending_refs: list[str] | None = None,
    children: RegisteredChildren | None = None,
) -> PipelineContext:
    turn = ChildrenTurn(children or make_children(), pending_refs)
    return PipelineContext(message=message, history=[], turns=[turn])


def children_turn(ctx: PipelineContext) -> ChildrenTurn:
    turn = ctx.turns[0]
    assert isinstance(turn, ChildrenTurn)
    return turn


def interp(
    reference: ChildReference,
    refs: list[str] | None = None,
    ctx: PipelineContext | None = None,
) -> Interpretation:
    return turn_interpretation_type(ctx or context()).model_validate(
        {
            "reasoning": "test",
            "intent": "caregiver_support",
            "child_reference": reference,
            "child_refs": refs or [],
        }
    )


def draft(message: str, mentioned: list[str] | None = None) -> DraftResponse:
    return turn_draft_type(context()).model_validate(
        {"message": message, "mentioned_child_refs": mentioned or []}
    )


def selection(interpretation: Interpretation) -> ChildSelection:
    return ChildSelection.of(interpretation)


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


def test_registered_children_order_refs_and_age():
    children = make_children()
    assert [r.name for r in children.records] == [
        "Pedro Souza",
        "Ana Clara Souza",
        "Ana Beatriz Souza",
    ]
    assert children.refs == ["child_1", "child_2", "child_3"]
    assert children.get("child_1").age == 9


def test_named_in_requires_unique_first_name():
    children = make_children()
    assert children.named_in("O Pedro está bem") == {"child_1"}
    assert children.named_in("a aninha chorou") == {"child_2"}
    assert children.named_in("A Ana dormiu") == set()
    assert children.named_in("Ana Beatriz dormiu") == {"child_3"}


def test_named_in_prefers_longest_overlapping_name():
    children = RegisteredChildren.from_children(
        [
            Child(id=uuid4(), name="Criança Teste 7A", nickname="Alex Teste",
                  birth_date=date(2020, 5, 10), sex=Sex.FEMALE),
            Child(id=uuid4(), name="Criança Teste 7B", nickname="Alex Teste 2",
                  birth_date=date(2021, 8, 15), sex=Sex.MALE),
        ],
        today=TODAY,
    )  # fmt: skip
    assert children.named_in("Sobre a Criança Teste 7B (Alex Teste 2)") == {"child_2"}
    assert children.named_in("O Alex Teste 2 dormiu") == {"child_2"}
    assert children.named_in("O Alex Teste dormiu") == {"child_1"}


def test_interpretation_type_rejects_unknown_ref_and_intent():
    model = turn_interpretation_type(context())
    with pytest.raises(ValueError):
        model.model_validate(
            {"reasoning": "x", "intent": "caregiver_support",
             "child_reference": "identified", "child_refs": ["child_9"]}
        )  # fmt: skip
    with pytest.raises(ValueError):
        model.model_validate(
            {"reasoning": "x", "intent": "unknown", "child_reference": "none"}
        )


@pytest.mark.parametrize(
    ("reference", "refs", "ok"),
    [
        (ChildReference.IDENTIFIED, ["child_1"], True),
        (ChildReference.IDENTIFIED, [], False),
        (ChildReference.AMBIGUOUS, ["child_2", "child_3"], True),
        (ChildReference.NONE, ["child_1"], False),
    ],
)
def test_check_interpretation(reference, refs, ok):
    turn = children_turn(context())
    assert (turn.check_interpretation(interp(reference, refs)) == []) is ok


def test_check_draft_blocks_undeclared_and_unrelated_children():
    turn = children_turn(context())
    identified = interp(ChildReference.IDENTIFIED, ["child_1"])
    assert turn.check_draft(draft("O Pedro vai bem.", ["child_1"]), identified) == []
    assert turn.check_draft(draft("O Pedro vai bem."), identified) == []
    assert turn.check_draft(draft("A Aninha vai bem."), identified)
    assert turn.check_draft(draft("Pedro e Aninha", ["child_1", "child_2"]), identified)
    assert turn.check_draft(draft("Veja child_1"), interp(ChildReference.NONE))


def test_clarification_is_rendered_by_code_in_order():
    turn = children_turn(context())
    ambiguous = interp(ChildReference.AMBIGUOUS, ["child_3", "child_2"])
    message = draft("De qual criança você fala?")
    assert turn.check_draft(message, ambiguous) == []
    assert turn.render(message.message, ambiguous) == (
        "De qual criança você fala?\n\n"
        "1. Ana Beatriz Souza, 5 anos\n"
        "2. Ana Clara Souza (Aninha), 7 anos"
    )


def test_responder_payload_withholds_children_in_clarification():
    turn = children_turn(context())
    payload: dict[str, Any] = {
        "prior_attempts": [{"issues": ["Pedro Souza named"], "message": "Pedro"}]
    }
    turn.payload("responder", payload, interp(ChildReference.AMBIGUOUS, ["child_1"]))
    assert isinstance(payload["registered_children"], str)
    assert payload["interpretation"]["candidate_count"] == 1
    assert payload["prior_attempts"] == [{"issues": ["[criança] named"]}]


@pytest.mark.parametrize(
    ("message", "pending", "expected"),
    [
        ("Meu filho não quer ir à escola", [], ChildReference.AMBIGUOUS),
        ("O Pepe não quer ir à escola", [], ChildReference.IDENTIFIED),
        ("Ela está bem?", ["child_1", "child_2"], ChildReference.IDENTIFIED),
    ],
)
def test_identified_child_requires_evidence(message, pending, expected):
    ctx = context(message, pending)
    result = children_turn(ctx).refine(
        interp(ChildReference.IDENTIFIED, ["child_1"], ctx), ctx
    )
    assert selection(result).child_reference == expected
    assert selection(result).child_refs == ["child_1"]


def test_identified_child_named_in_history_is_kept():
    ctx = context("Ele melhorou")
    ctx.history = [ModelRequest(parts=[UserPromptPart(content="O Pedro chorou")])]
    result = children_turn(ctx).refine(
        interp(ChildReference.IDENTIFIED, ["child_1"], ctx), ctx
    )
    assert selection(result).child_reference == ChildReference.IDENTIFIED


@pytest.mark.parametrize(
    ("message", "pending", "reference", "refs"),
    [
        ("número 2", ["child_2", "child_3"], ChildReference.IDENTIFIED, ["child_3"]),
        ("a primeira", ["child_2", "child_3"], ChildReference.IDENTIFIED, ["child_2"]),
        (
            "número 3",
            ["child_2", "child_3"],
            ChildReference.AMBIGUOUS,
            ["child_2", "child_3"],
        ),
        ("3", [], ChildReference.AMBIGUOUS, ["child_1", "child_2", "child_3"]),
        ("O Pepe tem 9 anos?", [], ChildReference.IDENTIFIED, ["child_1"]),
    ],
)
def test_option_selection_uses_presented_options(message, pending, reference, refs):
    ctx = context(message, pending)
    result = children_turn(ctx).refine(
        interp(ChildReference.IDENTIFIED, ["child_1"], ctx), ctx
    )
    assert selection(result).child_reference == reference
    assert selection(result).child_refs == refs


def only_benicio() -> RegisteredChildren:
    return RegisteredChildren.from_children(
        [Child(id=uuid4(), name="Benício", nickname="Benício",
               birth_date=date(2020, 5, 1), sex=Sex.MALE)],
        today=TODAY,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("message", "reference"),
    [
        ("quantos filhos meus você tem registrados aí?", ChildReference.AMBIGUOUS),
        ("Meu filho não quer ir à escola", ChildReference.IDENTIFIED),
    ],
)
def test_single_child_never_needs_confirmation(message, reference):
    ctx = context(message, children=only_benicio())
    result = children_turn(ctx).refine(interp(reference, ["child_1"], ctx), ctx)
    assert selection(result).child_reference == ChildReference.IDENTIFIED
    assert selection(result).child_refs == ["child_1"]


def test_nickname_equal_to_name_is_not_repeated():
    assert only_benicio().describe("child_1") == "Benício, 6 anos"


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
    ids = children_turn(ctx).children.ids
    pipeline = ChatPipeline(
        FakeInterpreter(interp(ChildReference.AMBIGUOUS, ["child_3", "child_2"])),
        FakeResponder(draft("Qual delas?")),
        FakeJudge(approve()),
    )
    result = await pipeline.run(ctx)
    assert result.approved
    assert result.response_type == "child_context"
    assert result.state == {
        "registered_children": {"pending": [str(ids["child_2"]), str(ids["child_3"])]}
    }


@pytest.mark.anyio
async def test_pipeline_retries_interpretation_after_judge():
    interpreter = FakeInterpreter(
        interp(ChildReference.IDENTIFIED, ["child_2"]),
        interp(ChildReference.AMBIGUOUS, ["child_2", "child_3"]),
    )
    pipeline = ChatPipeline(
        interpreter,
        FakeResponder(draft("A Aninha", ["child_2"]), draft("Qual delas?")),
        FakeJudge(reject(ReviewDecision.RETRY_INTERPRETATION), approve()),
    )
    result = await pipeline.run(context("A Aninha está cansada"))
    assert result.approved and interpreter.calls == 2


@pytest.mark.anyio
async def test_pipeline_never_sends_unapproved_message():
    pipeline = ChatPipeline(
        FakeInterpreter(interp(ChildReference.NONE)),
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
