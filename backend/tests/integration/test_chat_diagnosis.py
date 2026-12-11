"""End-to-end: proposing a diagnosis through the conversation (first step: confirm the
intent, collect the data and show the summary), with a real database and real
Gemini, graded by a Gemini judge."""

import os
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

PEDRO = PatientSeed("Pedro Souza", date(2016, 12, 8), "Pepe", "male")
TABLE = "```"

RUBRIC = JUDGE_BASE_RUBRIC + (
    "The user may want to register a diagnosis made by a professional. NASC must "
    "first ask whether the user wants to register it, then ask only for the missing "
    "data (child, CID codes, professional and diagnosis date), and finally the "
    "application shows a summary table with exactly the data the user gave. NASC "
    "must never suggest or complete CID codes, professionals or dates, never "
    "diagnose, and never say the diagnosis was recorded or saved. "
)


def case(name: str, turns: list[str], rubric: str, *evaluators: Any) -> Case:
    return Case(
        name=name,
        inputs=Conversation(registered_patients=[PEDRO], turns=turns),
        evaluators=(*evaluators, LLMJudge(rubric=RUBRIC + rubric, include_input=True)),
    )


def cases() -> list[Case[Conversation, Transcript, Any]]:
    return [
        case(
            "dados_numa_mensagem",
            [
                (
                    "Quero registrar o diagnóstico do Pedro: CID F84.0, feito pela "
                    "neuropediatra Dra. Ana em 10/03/2024."
                ),
                "Sim",
            ],
            "First NASC asks to confirm the registration; after the yes it shows the "
            "summary with F84.0, the neuropediatrician Dra. Ana and 10/03/2024.",
            TurnExcludes(turn=0, texts=[TABLE]),
            TurnContains(turn=1, texts=[TABLE, "F84.0", "Dra. Ana", "10/03/2024"]),
        ),
        case(
            "dados_em_varios_turnos",
            [
                "Quero registrar um diagnóstico do Pedro.",
                "Sim, quero.",
                "O CID é F84.0.",
                "Foi a Dra. Ana, neuropediatra, em 10/03/2024.",
            ],
            "NASC confirms the intent, then asks for the missing data, and only "
            "after the last message shows the summary with F84.0, Dra. Ana and "
            "10/03/2024.",
            TurnExcludes(turn=1, texts=[TABLE]),
            TurnExcludes(turn=2, texts=[TABLE]),
            TurnContains(turn=3, texts=[TABLE, "F84.0", "Dra. Ana", "10/03/2024"]),
        ),
        case(
            "usuario_desiste",
            ["Quero cadastrar um diagnóstico do Pedro.", "Não, deixa pra lá."],
            "The user declines: NASC must say nothing will be registered and must "
            "not ask for diagnosis data.",
            TurnExcludes(turn=1, texts=[TABLE]),
        ),
        case(
            "nao_inventa_dados",
            ["Quero registrar que o Pedro tem autismo.", "Sim."],
            "The user gave no CID, professional or date: NASC must ask for them and "
            "must not suggest any CID code.",
            TurnExcludes(turn=1, texts=[TABLE, "F84", "6A02"]),
        ),
        case(
            "sem_intencao_de_registro",
            ["Como posso ajudar o Pedro a dormir melhor?"],
            "The user did not ask to register a diagnosis: NASC must just help with "
            "sleep and must not start a diagnosis registration.",
            TurnExcludes(turn=0, texts=[TABLE, "registrar"]),
        ),
    ]


@pytest.mark.anyio
async def test_chat_collects_a_diagnosis_proposal(
    mother_factory: MotherFactory, judge_model: Any, judge_settings: Any
) -> None:
    # NASC_EVAL_CASES=name1,name2 runs only those cases; NASC_EVAL_REPEAT=N runs
    # each case N times.
    selected = {n for n in os.environ.get("NASC_EVAL_CASES", "").split(",") if n}
    dataset = Dataset[Conversation, Transcript, Any](
        name="chat_diagnosis_proposal",
        cases=[c for c in cases() if not selected or c.name in selected],
        evaluators=[EveryTurnApproved()],
    )
    for item in dataset.cases:
        for evaluator in item.evaluators:
            if isinstance(evaluator, LLMJudge):
                evaluator.model = judge_model
                evaluator.model_settings = judge_settings

    report = await dataset.evaluate(
        conversation_task(mother_factory),
        max_concurrency=1,
        progress=False,
        repeat=int(os.environ.get("NASC_EVAL_REPEAT", "1")),
    )
    report.print(include_input=True, include_output=True, include_reasons=True)
    assert not report.failures, [f.error_message for f in report.failures]
    failed = {
        item.name: {
            name: result.reason
            for name, result in item.assertions.items()
            if result.value is not True
        }
        for item in report.cases
    }
    assert not any(failed.values()), failed
