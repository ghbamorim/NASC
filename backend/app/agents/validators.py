from pydantic_ai import ModelRetry, RunContext

from app.agents.dependencies import NascDependencies
from app.schemas.agent_response import AgentResponse, AgentResponseType
from app.schemas.child_resolution import ClinicalIntent
from app.schemas.clinical_block import ClinicalBlockReason

CONDITION_NAMES = {
    "ASD": "Transtorno do Espectro Autista (TEA)",
    "ADHD": "Transtorno do Déficit de Atenção e Hiperatividade (TDAH)",
    "EPILEPSY": "Epilepsia",
    "ID": "Deficiência Intelectual",
}

SOURCE_NAMES = {
    "caregiver_report": "Relato do responsável",
    "professional_assessment": "Avaliação profissional informada pelo responsável",
}

SUPPORT_LEVEL_NAMES = {
    "level_1": "Nível 1",
    "level_2": "Nível 2",
    "level_3": "Nível 3",
}

CLINICAL_BLOCK_MESSAGES = {
    ClinicalBlockReason.CHILD_UNRESOLVED: (
        "Não foi possível identificar com segurança a criança "
        "à qual sua solicitação se refere."
    ),
    ClinicalBlockReason.CONDITION_NOT_FOUND: (
        "Não foi possível identificar a condição clínica solicitada "
        "no catálogo do NASC."
    ),
    ClinicalBlockReason.INVALID_SUPPORT_LEVEL: (
        "O nível de suporte informado não é aplicável à condição clínica. "
        "Atualmente, o nível de suporte é permitido apenas para o TEA."
    ),
    ClinicalBlockReason.INVALID_DIAGNOSIS_DATE: (
        "A data do diagnóstico não pode ser posterior à data atual."
    ),
    ClinicalBlockReason.DUPLICATE_DIAGNOSIS: (
        "Já existe um diagnóstico ativo dessa condição clínica "
        "para a criança selecionada. "
        "Caso deseje alterar as informações, solicite uma revisão."
    ),
    ClinicalBlockReason.CLINICAL_INTENT_MISMATCH: (
        "Não foi possível determinar com segurança a operação clínica "
        "solicitada. Informe se deseja registrar, revisar ou invalidar "
        "um diagnóstico."
    ),
    ClinicalBlockReason.CLINICAL_INFORMATION_MISMATCH: (
        "Não foi possível preservar com segurança as informações "
        "clínicas fornecidas. Por favor, esclareça os dados "
        "que deseja registrar ou alterar."
    ),
}

PROPOSAL_TOOLS = (
    "propose_diagnosis",
    "propose_diagnosis_revision",
    "propose_diagnosis_discard",
)

MUTATION_INTENTS = frozenset(
    {
        ClinicalIntent.CREATE,
        ClinicalIntent.REVISE,
        ClinicalIntent.DISCARD,
    }
)


def render_linked_children(deps: NascDependencies) -> str:
    children = deps.get_tool_result("list_children")

    if not children:
        return "Não há crianças vinculadas à sua conta."

    lines = ["Crianças vinculadas à sua conta:"]

    for child in children:
        name = child["name"]

        if child["nickname"]:
            name += f" ({child['nickname']})"

        lines.append(f"- {name}")

    return "\n".join(lines)


def render_clinical_conditions(deps: NascDependencies) -> str:
    conditions = deps.get_tool_result("list_clinical_conditions")

    if not conditions:
        return "Não há condições clínicas cadastradas."

    lines = ["Condições clínicas disponíveis:"]

    for condition in conditions:
        name = CONDITION_NAMES.get(condition.code, condition.name)
        lines.append(f"- {name}")

    return "\n".join(lines)


def render_child_diagnoses(deps: NascDependencies) -> str:
    children = deps.get_tool_result("list_children")
    diagnoses_by_child = deps.get_tool_result("get_child_diagnoses")
    conditions = deps.get_tool_result("list_clinical_conditions")

    children_by_id = {child["id"]: child for child in children}
    conditions_by_id = {condition.id: condition for condition in conditions}

    lines = []

    for child_id, diagnoses in diagnoses_by_child.items():
        child = children_by_id.get(child_id)

        if child is None:
            raise ModelRetry(
                "Retrieve the current linked children before presenting diagnoses."
            )

        lines.append(f"**{child['name']}**")

        if deps.condition_id is not None:
            diagnoses = [
                diagnosis
                for diagnosis in diagnoses
                if diagnosis.condition_id == deps.condition_id
            ]

        if not diagnoses:
            if deps.condition_id is not None:
                lines.append(
                    "Não há diagnóstico ativo registrado "
                    "para a condição clínica solicitada."
                )
            else:
                lines.append("Não há diagnósticos ativos registrados.")

            lines.append("")
            continue

        for diagnosis in diagnoses:
            condition = conditions_by_id.get(diagnosis.condition_id)

            if condition is None:
                raise ModelRetry("Retrieve the current clinical conditions catalog.")

            name = CONDITION_NAMES.get(
                condition.code,
                condition.name,
            )

            lines.append(f"- Diagnóstico: {name}")

            if diagnosis.support_level is not None:
                support_level = SUPPORT_LEVEL_NAMES[diagnosis.support_level.value]
                lines.append(f"  - Nível de suporte: {support_level}")

            if diagnosis.diagnosed_at is not None:
                diagnosed_at = diagnosis.diagnosed_at.strftime("%d/%m/%Y")
                lines.append(f"  - Data: {diagnosed_at}")

            source = SOURCE_NAMES[diagnosis.source.value]
            lines.append(f"  - Origem: {source}")

        lines.append("")

    return "\n".join(lines).strip()


def render_unresolved_child(deps: NascDependencies) -> str:
    if not deps.was_tool_executed("list_children"):
        return (
            CLINICAL_BLOCK_MESSAGES[ClinicalBlockReason.CHILD_UNRESOLVED]
            + "\n\nInforme o nome completo ou apelido da criança."
        )

    children = deps.get_tool_result("list_children")

    if not children:
        return "Não há crianças vinculadas à sua conta."

    return (
        f"{CLINICAL_BLOCK_MESSAGES[ClinicalBlockReason.CHILD_UNRESOLVED]}\n\n"
        f"{render_linked_children(deps)}\n\n"
        "Informe o nome completo ou apelido da criança."
    )


def render_clinical_blocks(deps: NascDependencies) -> str:
    blocks = deps.get_clinical_blocks()
    messages = []

    for reason in ClinicalBlockReason:
        if reason not in blocks:
            continue

        if reason == ClinicalBlockReason.CHILD_UNRESOLVED:
            messages.append(render_unresolved_child(deps))
        else:
            messages.append(CLINICAL_BLOCK_MESSAGES[reason])

    return "\n\n".join(messages)


def has_successful_proposal(deps: NascDependencies) -> bool:
    return any(deps.was_tool_executed(tool_name) for tool_name in PROPOSAL_TOOLS)


def resolve_response_type(
    deps: NascDependencies,
    response_type: AgentResponseType,
) -> AgentResponseType:
    intent = deps.clinical_information.intent

    if has_successful_proposal(deps):
        return AgentResponseType.CLINICAL_PROPOSAL

    if intent in MUTATION_INTENTS:
        return AgentResponseType.GENERAL

    if intent == ClinicalIntent.QUERY:
        return AgentResponseType.CHILD_DIAGNOSES

    return response_type


async def validate_agent_response(
    ctx: RunContext[NascDependencies],
    output: AgentResponse,
) -> AgentResponse:
    deps = ctx.deps

    if deps.has_clinical_blocks():
        return AgentResponse(
            type=AgentResponseType.GENERAL,
            message=render_clinical_blocks(deps),
        )

    if (
        output.type == AgentResponseType.CLINICAL_PROPOSAL
        and not has_successful_proposal(deps)
    ):
        raise ModelRetry(
            "A clinical proposal must be successfully created "
            "before returning a clinical_proposal response."
        )

    output.type = resolve_response_type(
        deps,
        output.type,
    )

    required_tools = {
        AgentResponseType.LINKED_CHILDREN: ("list_children",),
        AgentResponseType.CLINICAL_CONDITIONS: ("list_clinical_conditions",),
        AgentResponseType.CHILD_DIAGNOSES: (
            "list_children",
            "get_child_diagnoses",
            "list_clinical_conditions",
        ),
        AgentResponseType.CLINICAL_PROPOSAL: ("list_children",),
    }

    for tool_name in required_tools.get(output.type, ()):
        if not deps.was_tool_executed(tool_name):
            raise ModelRetry(
                f"Call {tool_name} successfully before "
                f"returning a {output.type.value} response."
            )

    match output.type:
        case AgentResponseType.LINKED_CHILDREN:
            output.message = render_linked_children(deps)

        case AgentResponseType.CLINICAL_CONDITIONS:
            output.message = render_clinical_conditions(deps)

        case AgentResponseType.CHILD_DIAGNOSES:
            output.message = render_child_diagnoses(deps)

        case AgentResponseType.GENERAL:
            if deps.clinical_information.intent in MUTATION_INTENTS:
                output.message = (
                    "Nenhuma proposta de alteração clínica foi criada.\n\n"
                    f"{output.message}"
                )

    return output
