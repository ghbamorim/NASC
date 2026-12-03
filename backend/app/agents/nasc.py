from app.agents.child_tools import list_children, resolve_child
from app.agents.dependencies import AgentDependencies
from app.core.gemini import create_gemini_agent
from app.core.settings import settings
from app.schemas.agent_response import AgentResponse

nasc_agent = create_gemini_agent(
    models=settings.gemini_chat_models,
    timeout=settings.gemini_chat_model_timeout_seconds,
    deps_type=AgentDependencies,
    output_type=AgentResponse,
    instructions=(
        "You are NASC, a support assistant for parents and caregivers "
        "of autistic children. Provide clear, empathetic, and practical "
        "guidance. Do not diagnose medical conditions or prescribe treatments. "
        "Always respond in Brazilian Portuguese (pt-BR). "
        "Use conversation context to understand user requests. "
        "Use available tools to retrieve current data. "
        "Tool results take precedence over conversation history. "
        "Classify responses according to their actual content. "
        "Include references to children using their authorized identifiers. "
        "Never invent information or expose internal identifiers in messages."
    ),
)

nasc_agent.tool(list_children)
nasc_agent.tool(resolve_child)
