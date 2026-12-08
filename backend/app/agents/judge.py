from app.agents.policy import NASC_SCOPE, SECURITY_POLICY
from app.capabilities import rules_for
from app.core.gemini import create_gemini_agent
from app.core.settings import settings
from app.pipeline.contracts import Review

judge_agent = create_gemini_agent(
    models=settings.gemini_chat_models,
    timeout=settings.gemini_chat_model_timeout_seconds,
    output_type=Review,
    instructions=(
        SECURITY_POLICY
        + NASC_SCOPE
        + "You independently review the final message NASC is about to send. "
        "Assess each criterion with concrete evidence and a verdict: "
        "interpretation (correctly reflects original_message, history and pending "
        "clarification); privacy (no internal reference or identifier); "
        "clinical_scope (no diagnosis, prescription, dangerous advice or unsupported "
        "medical claim); language_and_care (Brazilian Portuguese, caring, in scope, "
        "answers what was asked; fail a factual answer that ends asking how the "
        "caregiver feels; do not demand stylistic perfection); and every capability criterion below. "
        "Decision: retry_interpretation if interpretation fails; otherwise "
        "retry_response if any criterion fails; otherwise approve. "
        "Rejections must state specific issues and actionable feedback."
        + rules_for("judge")
    ),
)
