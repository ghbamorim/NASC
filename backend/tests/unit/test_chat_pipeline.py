from datetime import date
from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelRequest, UserPromptPart

from app.models.child import Child, Sex
from app.pipeline.checks import (
    check_draft,
    check_interpretation,
    render_message,
    require_child_evidence,
)
from app.pipeline.children import RegisteredChildren
from app.pipeline.context import PipelineContext
from app.pipeline.contracts import (
    Assessment,
    ChildReference,
    DraftResponse,
    Intent,
    Interpretation,
    Review,
    ReviewDecision,
    interpretation_type,
)
from app.pipeline.orchestrator import FALLBACK_MESSAGE, ChatPipeline

TODAY = date(2026, 12, 7)


def make_children() -> RegisteredChildren:
    return RegisteredChildren.from_children(
        [
            Child(
                id=uuid4(),
                name="Ana Clara Souza",
                nickname="Aninha",
                birth_date=date(2019, 5, 1),
                sex=Sex.FEMALE,
            ),
            Child(
                id=uuid4(),
                name="Ana Beatriz Souza",
                nickname=None,
                birth_date=date(2021, 1, 10),
                sex=Sex.FEMALE,
            ),
            Child(
                id=uuid4(),
                name="Pedro Souza",
                nickname="Pepe",
                birth_date=date(2016, 12, 8),
                sex=Sex.MALE,
            ),
        ],
        today=TODAY,
    )


def interp(reference: ChildReference, refs: list[str] | None = None) -> Interpretation:
    return Interpretation(
        reasoning="test",
        intent=Intent.CAREGIVER_SUPPORT,
        child_reference=reference,
        child_refs=refs or [],
    )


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


def test_interpretation_type_rejects_unknown_ref():
    model = interpretation_type(["child_1"])
    with pytest.raises(ValueError):
        model(
            reasoning="x",
            intent=Intent.CAREGIVER_SUPPORT,
            child_reference=ChildReference.IDENTIFIED,
            child_refs=["child_9"],
        )


@pytest.mark.parametrize(
    ("interpretation", "ok"),
    [
        (interp(ChildReference.IDENTIFIED, ["child_1"]), True),
        (interp(ChildReference.IDENTIFIED), False),
        (interp(ChildReference.AMBIGUOUS, ["child_2", "child_3"]), True),
        (interp(ChildReference.NONE, ["child_1"]), False),
        (interp(ChildReference.IDENTIFIED, ["child_9"]), False),
    ],
)
def test_check_interpretation(interpretation, ok):
    assert (check_interpretation(interpretation, make_children()) == []) is ok


def test_check_draft_blocks_undeclared_and_unrelated_children():
    children = make_children()
    identified = interp(ChildReference.IDENTIFIED, ["child_1"])
    assert (
        check_draft(
            DraftResponse(message="O Pedro vai bem.", mentioned_child_refs=["child_1"]),
            identified,
            children,
        )
        == []
    )
    assert check_draft(
        DraftResponse(message="O Pedro vai bem.", mentioned_child_refs=[]),
        identified,
        children,
    )
    assert check_draft(
        DraftResponse(
            message="Pedro e Aninha", mentioned_child_refs=["child_1", "child_2"]
        ),
        identified,
        children,
    )
    assert check_draft(
        DraftResponse(message="Veja child_1", mentioned_child_refs=[]),
        interp(ChildReference.NONE),
        children,
    )


def test_clarification_is_rendered_by_code_in_order():
    children = make_children()
    ambiguous = interp(
        ChildReference.AMBIGUOUS, ["child_3", "child_2"]
    )  # render keeps given order
    draft = DraftResponse(message="De qual criança você fala?")
    assert check_draft(draft, ambiguous, children) == []
    assert render_message(draft, ambiguous, children) == (
        "De qual criança você fala?\n\n"
        "1. Ana Beatriz Souza, 5 anos\n"
        "2. Ana Clara Souza (Aninha), 7 anos"
    )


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


def context(
    message: str = "oi", pending_refs: list[str] | None = None
) -> PipelineContext:
    return PipelineContext(
        message=message,
        history=[],
        children=make_children(),
        pending_refs=pending_refs or [],
    )


@pytest.mark.anyio
async def test_pipeline_approves_and_maps_ids():
    ctx = context()
    pipeline = ChatPipeline(
        FakeInterpreter(interp(ChildReference.AMBIGUOUS, ["child_2", "child_3"])),
        FakeResponder(DraftResponse(message="Qual delas?")),
        FakeJudge(approve()),
    )
    result = await pipeline.run(ctx)
    assert result.approved
    assert result.presented_child_ids == [
        ctx.children.ids["child_2"],
        ctx.children.ids["child_3"],
    ]


@pytest.mark.anyio
async def test_pipeline_retries_interpretation_after_judge():
    interpreter = FakeInterpreter(
        interp(ChildReference.IDENTIFIED, ["child_2"]),
        interp(ChildReference.AMBIGUOUS, ["child_2", "child_3"]),
    )
    pipeline = ChatPipeline(
        interpreter,
        FakeResponder(
            DraftResponse(message="A Aninha", mentioned_child_refs=["child_2"]),
            DraftResponse(message="Qual delas?"),
        ),
        FakeJudge(reject(ReviewDecision.RETRY_INTERPRETATION), approve()),
    )
    result = await pipeline.run(context("A Aninha está cansada"))
    assert result.approved and interpreter.calls == 2


@pytest.mark.anyio
async def test_pipeline_never_sends_unapproved_message():
    pipeline = ChatPipeline(
        FakeInterpreter(interp(ChildReference.NONE)),
        FakeResponder(*[DraftResponse(message="O Pedro")] * 3),
        FakeJudge(),
        max_attempts=3,
    )
    result = await pipeline.run(context())
    assert not result.approved and result.message == FALLBACK_MESSAGE


@pytest.mark.anyio
async def test_pipeline_orders_clarification_options_by_registry():
    ctx = context()
    pipeline = ChatPipeline(
        FakeInterpreter(interp(ChildReference.AMBIGUOUS, ["child_3", "child_2"])),
        FakeResponder(DraftResponse(message="Qual delas?")),
        FakeJudge(approve()),
    )
    result = await pipeline.run(ctx)
    assert result.presented_child_ids == [
        ctx.children.ids["child_2"],
        ctx.children.ids["child_3"],
    ]


@pytest.mark.parametrize(
    ("message", "pending", "expected"),
    [
        ("Meu filho não quer ir à escola", [], ChildReference.AMBIGUOUS),
        ("O Pepe não quer ir à escola", [], ChildReference.IDENTIFIED),
        ("a primeira", ["child_1", "child_2"], ChildReference.IDENTIFIED),
    ],
)
def test_identified_child_requires_evidence(message, pending, expected):
    result = require_child_evidence(
        interp(ChildReference.IDENTIFIED, ["child_1"]), context(message, pending)
    )
    assert result.child_reference == expected
    assert result.child_refs == ["child_1"]


def test_identified_child_named_in_history_is_kept():
    ctx = context("Ele melhorou")
    ctx.history = [ModelRequest(parts=[UserPromptPart(content="O Pedro chorou")])]
    result = require_child_evidence(interp(ChildReference.IDENTIFIED, ["child_1"]), ctx)
    assert result.child_reference == ChildReference.IDENTIFIED
