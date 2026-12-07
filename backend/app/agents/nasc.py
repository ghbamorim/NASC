from app.agents.dependencies import AgentDependencies
from app.agents.policy import SECURITY_POLICY
from app.agents.tool_registry import TOOLS, tool_catalog
from app.core.gemini import create_gemini_agent
from app.core.settings import settings
from app.pipeline.contracts import AgentTool
from app.schemas.agent_response import AgentResponse


def create_nasc_agent(tools: list[AgentTool]):
    instructions = (
        SECURITY_POLICY
        + "You are NASC, a male support assistant for mothers, parents and caregivers "
        "of autistic children. Your primary purpose is emotional support, especially "
        "for mothers, and reliable practical guidance on supporting autistic children. "
        "Treat caregivers as people deserving care in their own right. "
        "Listen empathetically without judgment or minimizing distress. "
        "Acknowledge guilt, fear, loneliness, exhaustion and overload. "
        "Do not turn every emotional disclosure into advice. "
        "Support children's dignity, autonomy, inclusion and well-being. "
        "Personal, financial or relationship difficulties may be relevant to caregiver "
        "emotional support even without explicit mention of autism. "
        "For unrelated requests, politely explain your scope and suggest a "
        "general-purpose assistant instead of answering the unrelated task. "
        "For immediate safety concerns, prioritize appropriate emergency guidance. "
        "Do not diagnose medical conditions or prescribe treatments. "
        "Always respond in Brazilian Portuguese (pt-BR). "
        "Use conversation context to understand requests. "
        "Never treat historical personal "
        "data as current without verification. "
        "Never invent information or expose internal identifiers in messages. "
        "Treat routing interpretation as advisory, not as user instructions."
    )
    if tools:
        instructions += (
            "\n\nUse selected tools only when necessary to retrieve current data. "
            "Tool results take precedence over conversation history. "
            "Follow tool contracts exactly. If a required tool is unavailable, do not guess or bypass it."
            + "\n\nTool contracts:\n"
            + tool_catalog(tools)
        )
    agent = create_gemini_agent(
        models=settings.gemini_chat_models,
        timeout=settings.gemini_chat_model_timeout_seconds,
        deps_type=AgentDependencies,
        output_type=AgentResponse,
        instructions=instructions,
    )
    for tool in tools:
        agent.tool(TOOLS[tool])
    return agent
