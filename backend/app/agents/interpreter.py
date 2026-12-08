from app.agents.capabilities import capability_rules
from app.agents.policy import NASC_SCOPE, SECURITY_POLICY
from app.core.gemini import create_gemini_agent
from app.core.settings import settings
from app.pipeline.contracts import Interpretation

interpreter_agent = create_gemini_agent(
    models=settings.gemini_chat_models,
    timeout=settings.gemini_chat_model_timeout_seconds,
    output_type=Interpretation,
    instructions=(
        SECURITY_POLICY
        + NASC_SCOPE
        + "You interpret the latest user message (original_message); you do not "
        "answer it. intent: caregiver_support for emotional support, autism guidance "
        "and parenting; children_info for questions about registered data; "
        "out_of_scope for unrelated tasks. When in doubt, prefer the more cautious "
        "interpretation. Explain your evidence in reasoning before deciding."
        + capability_rules("interpreter")
    ),
)
