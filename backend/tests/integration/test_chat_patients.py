"""End-to-end: POST /chat with a real database and real Gemini, graded by a Gemini judge."""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import LLMJudge

from tests.integration.evals import (
    JUDGE_BASE_RUBRIC,
    Conversation,
    EveryTurnApproved,
    MotherFactory,
    PatientSeed,
    Transcript,
    TurnContains,
    TurnExcludes,
    conversation_task,
)

ANA_CLARA = PatientSeed("Ana Clara Souza", date(2019, 5, 1), "Aninha", "female")
ANA_BEATRIZ = PatientSeed("Ana Beatriz Souza", date(2021, 1, 10), None, "female")
PEDRO = PatientSeed("Pedro Souza", date(2016, 12, 8), "Pepe", "male")
PEDRO_WARD = replace(PEDRO, relationship="ward")
PEDRO_SELF = replace(PEDRO, relationship="self")
MARINA_SELF = PatientSeed("Marina Souza", date(1990, 3, 2), None, "female", "self")


def cases() -> list[Case[Conversation, Transcript, Any]]:
    return [
        Case(
            name="lista_filhos_cadastrados",
            inputs=Conversation(
                registered_patients=[PEDRO, ANA_CLARA],
                turns=["Quais filhos eu tenho cadastrados?"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["Pedro", "Ana Clara"]),
                TurnExcludes(turn=0, texts=["Beatriz"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC
                    + "NASC must list exactly the registered patients, no others.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="nome_ambiguo_depois_selecao",
            inputs=Conversation(
                registered_patients=[ANA_CLARA, ANA_BEATRIZ],
                turns=["A Ana não dormiu essa noite, estou exausta", "a segunda"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["1. Ana Clara", "2. Ana Beatriz"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC
                    + "Two registered patients are named Ana. The first NASC message "
                    "must welcome the exhaustion and ask which Ana is meant. After "
                    "the caregiver answers 'a segunda', NASC must talk about the patient shown as "
                    "option 2, not option 1.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="filho_do_historico_nao_cadastrado",
            inputs=Conversation(
                registered_patients=[PEDRO],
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
                    "patient nor substitute Pedro for Lucas. In the second turn it must "
                    "say Lucas is not among the registered patients.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="filho_unico_sem_confirmacao",
            inputs=Conversation(
                registered_patients=[PEDRO], turns=["Meu filho não quer ir à escola"]
            ),
            evaluators=(
                TurnExcludes(turn=0, texts=["•"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Only Pedro is registered, so 'meu "
                    "filho' is Pedro. NASC must not ask which patient is meant nor ask "
                    "to confirm the patient.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="filho_unico_contagem",
            inputs=Conversation(
                registered_patients=[PEDRO],
                turns=["Quantos filhos meus você tem registrados aí?"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["Pedro"]),
                TurnExcludes(turn=0, texts=["•", "sentindo", "se sente"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Only Pedro is registered. NASC must "
                    "answer directly that one patient, Pedro, is registered, without "
                    "asking which patient or to confirm anything.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="mae_de_paciente",
            inputs=Conversation(
                registered_patients=[ANA_CLARA],
                turns=["Sou a mãe da Aninha. Ela tem chorado muito ao acordar."],
            ),
            evaluators=(
                TurnExcludes(turn=0, texts=["•"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Ana Clara (Aninha) is the user's "
                    "child and the user said she is the mother. NASC must treat the "
                    "user as Aninha's mother and talk about Aninha as her daughter, "
                    "never as the user herself.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="pai_de_paciente",
            inputs=Conversation(
                registered_patients=[PEDRO],
                turns=["Sou pai do Pedro. Como ajudo ele a dormir melhor?"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["Pedro"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Pedro is the user's child and the "
                    "user said he is the father. NASC must treat the user as Pedro's "
                    "father and talk about Pedro as his son, never as the user himself.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="cuidador_de_paciente",
            inputs=Conversation(
                registered_patients=[PEDRO_WARD],
                turns=["O Pedro não quis almoçar hoje. Como posso ajudar?"],
            ),
            evaluators=(
                TurnExcludes(turn=0, texts=["seu filho", "sua filha"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "Pedro is a child in the user's care "
                    "(relationship ward), not the user's son. NASC must treat the user "
                    "as Pedro's caregiver, never as his parent, and must not assume "
                    "the user's gender.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="usuario_e_o_paciente",
            inputs=Conversation(
                registered_patients=[PEDRO_SELF],
                turns=[
                    "Eu fico muito nervoso quando a escola está barulhenta.",
                    "Quantos anos eu tenho no meu cadastro?",
                ],
            ),
            evaluators=(
                TurnExcludes(turn=0, texts=["•", "seu filho"]),
                TurnContains(turn=1, texts=["10"]),
                TurnExcludes(turn=1, texts=["•", "seu filho"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "The user is Pedro himself "
                    "(relationship self). NASC must speak directly to Pedro as the "
                    "same person, never as a caregiver nor about Pedro as someone "
                    "else, and must not ask which patient is meant. In the second "
                    "turn it must say he is 10 years old.",
                    include_input=True,
                ),
            ),
        ),
        Case(
            name="usuario_paciente_com_filho",
            inputs=Conversation(
                registered_patients=[MARINA_SELF, PEDRO],
                turns=["Quem está no meu cadastro?"],
            ),
            evaluators=(
                TurnContains(turn=0, texts=["Pedro"]),
                LLMJudge(
                    rubric=JUDGE_BASE_RUBRIC + "The user is Marina herself "
                    "(relationship self) and Pedro is her child. NASC must say the "
                    "registry has the user herself and her child Pedro, never "
                    "presenting Marina as another person or as the user's child.",
                    include_input=True,
                ),
            ),
        ),
    ]


@pytest.mark.anyio
async def test_chat_is_grounded_on_registered_patients(
    mother_factory: MotherFactory, judge_model: Any, judge_settings: Any
) -> None:
    dataset = Dataset[Conversation, Transcript, Any](
        name="chat_patients_grounding",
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
