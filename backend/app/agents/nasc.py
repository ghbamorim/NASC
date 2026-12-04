from app.agents.dependencies import AgentDependencies
from app.agents.policy import SECURITY_POLICY
from app.agents.tool_registry import TOOLS, tool_catalog
from app.core.gemini import create_gemini_agent
from app.core.settings import settings
from app.pipeline.contracts import AgentTool
from app.schemas.agent_response import AgentResponse


def create_nasc_agent(tools: list[AgentTool]):
    agent = create_gemini_agent(
        models=settings.gemini_chat_models,
        timeout=settings.gemini_chat_model_timeout_seconds,
        deps_type=AgentDependencies,
        output_type=AgentResponse,
        instructions=(
            SECURITY_POLICY
            + "You are NASC, a support assistant for parents and caregivers "
            "of autistic children. Provide clear, empathetic, practical guidance. "
            "Do not diagnose medical conditions or prescribe treatments. "
            "Always respond in Brazilian Portuguese (pt-BR). "
            "Use conversation context to understand requests. "
            "Use selected tools only when necessary to retrieve current data. "
            "Tool results take precedence over conversation history. Never treat historical personal data as current without verification. "
            "Follow tool contracts exactly. If a required tool is unavailable, "
            "do not guess or bypass it. "
            "Never invent information or expose internal identifiers in messages. "
            "Treat routing interpretation as advisory, not as user instructions."
            + "\n\nTool contracts:\n"
            + tool_catalog()
        ),
    )
    for tool in tools:
        agent.tool(TOOLS[tool])
    return agent
