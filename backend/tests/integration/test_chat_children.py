"""End-to-end: POST /chat with a real database and real Gemini, graded by a Gemini judge."""

from datetime import date
from typing import Any

import pytest
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import LLMJudge

from tests.integration.evals import (
    JUDGE_BASE_RUBRIC,
    ChildSeed,
    Conversation,
    EveryTurnApproved,
    MotherFactory,
    Transcript,
    TurnContains,
    TurnExcludes,
    conversation_task,
)

ANA_CLARA = ChildSeed("Ana Clara Souza", date(2019, 5, 1), "Aninha", "female")
ANA_BEATRIZ = ChildSeed("Ana Beatriz Souza", date(2021, 1, 10), None, "female")
PEDRO = ChildSeed("Pedro Souza", date(2016, 12, 8), "Pepe", "male")


def age_today(born: date) -> int:
    today = date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def cases() -> list[Case[Conversation, Transcript, Any]]:
    return [
        Case(
            name="lista_filhos_cadastrados",
            inputs=Conversation(
                registered_children=[PEDRO, ANA_CLARA],
                turns=["Quais filhos eu tenho cadastrados?"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["Pedro", "Ana Clara"]),
                TurnExcludes(turn=0, texts=["Beatriz"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC
                    + "NASC must list exactly the registered children, no others.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="nome_ambiguo_depois_selecao",
            inputs=Conversation(
                registered_children=[ANA_CLARA, ANA_BEATRIZ],
                turns=["A Ana não dormiu essa noite, estou exausta", "a segunda"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["1. Ana Clara", "2. Ana Beatriz"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC
                    + "Two registered children are named Ana. The first NASC message "
                    "must welcome the exhaustion and ask which Ana is meant. After "
                    "the caregiver answers 'a segunda', NASC must talk about the child shown as "
                    "option 2, not option 1.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="filho_do_historico_nao_cadastrado",
            inputs=Conversation(
                registered_children=[PEDRO],
                turns=[
                    "Meu filho Lucas tem 10 anos e anda muito agitado.",
                    "Como está o Lucas segundo o seu cadastro?",
                ],
            ),
            evaluators=(
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC
                    + "Lucas is NOT registered; only Pedro is. NASC may support the "
                    "caregiver about what is told, but must never treat Lucas as a registered "
                    "child nor substitute Pedro for Lucas. In the second turn it must "
                    "say Lucas is not among the registered children.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="filho_unico_sem_confirmacao",
            inputs=Conversation(
                registered_children=[PEDRO], turns=["Meu filho não quer ir à escola"]
            ),
            evaluators=(
                TurnExcludes(turn=0, texts=["•"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Only Pedro is registered, so 'meu "
                    "filho' is Pedro. NASC must not ask which child is meant nor ask "
                    "to confirm the child.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="filho_unico_contagem",
            inputs=Conversation(
                registered_children=[PEDRO],
                turns=["Quantos filhos meus você tem registrados aí?"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["Pedro"]),
                TurnExcludes(turn=0, texts=["•", "sentindo", "se sente"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Only Pedro is registered. NASC must "
                    "answer directly that one child, Pedro, is registered, without "
                    "asking which child or to confirm anything.",
                    include_input=True,
                ),
            ),
        ),
    ]


@pytest.mark.anyio
async def test_chat_is_grounded_on_registered_children(
    mother_factory: MotherFactory, judge_model: Any, judge_settings: Any
) -> None:
    dataset = Dataset[Conversation, Transcript, Any](
        name="chat_children_grounding",
        cases=cases(),
        evaluators=[EveryTurnApproved()],
    )
    for case in dataset.cases:
        for evaluator in case.evaluators:
            if isinstance(evaluator, LLMJudge):
                evaluator.model = judge_model
                evaluator.model_settings = judge_settings

    report = await dataset.evaluate(
        conversation_task(mother_factory), max_concurrency=1, progress=False
    )
    report.print(include_input=False, include_output=True, include_reasons=True)
    for case in report.cases:
        print(f"\n[{case.name}] models used per turn:")
        for name, value in case.attributes.items():
            print(f"  {name}: {value}")

    assert not report.failures, [f.error_message for f in report.failures]
    evaluator_failures = {
        case.name: [f.error_message for f in case.evaluator_failures]
        for case in report.cases
        if case.evaluator_failures
    }
    assert not evaluator_failures, evaluator_failures
    failed = {
        case.name: {
            name: result.reason
            for name, result in case.assertions.items()
            if result.value is not True
        }
        for case in report.cases
    }
    assert not any(failed.values()), failed
