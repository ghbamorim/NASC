import asyncio
import logging
from typing import Any
from uuid import UUID

from pydantic_ai.exceptions import (
    FallbackExceptionGroup,
    ModelAPIError,
    UnexpectedModelBehavior,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.capabilities import CAPABILITIES
from app.core.settings import settings
from app.pipeline.capability import Capability
from app.pipeline.context import PipelineContext, PipelineResult
from app.pipeline.orchestrator import FALLBACK_MESSAGE, ChatPipeline
from app.repositories.conversation import ConversationRepository

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(
        self,
        db: AsyncSession,
        conversation_repository: ConversationRepository | None = None,
    ) -> None:
        self.db = db
        self.repository = conversation_repository or ConversationRepository(db)

    async def get_existing_response(
        self,
        conversation_id: UUID,
        user_id: UUID,
        external_message_id: str,
    ) -> str | None:
        response = await self.repository.get_existing_response(
            conversation_id=conversation_id,
            user_id=user_id,
            external_message_id=external_message_id,
        )

        if response is None:
            return None

        logger.info("CACHED_RESPONSE_SUPPRESSED")

        return (
            "Esta mensagem já foi processada. "
            "Envie uma nova mensagem para obter uma resposta atualizada."
        )

    async def chat(
        self,
        user_id: UUID,
        message: str,
        conversation_id: UUID | None = None,
        external_message_id: str | None = None,
    ) -> tuple[UUID, str]:
        if conversation_id is not None and external_message_id is not None:
            existing_response = await self.get_existing_response(
                conversation_id=conversation_id,
                user_id=user_id,
                external_message_id=external_message_id,
            )

            if existing_response is not None:
                return conversation_id, existing_response

        history: list[ModelMessage] = []
        previous_state: dict[str, Any] = {}

        if conversation_id is None:
            conversation = await self.repository.create(
                user_id=user_id,
            )
        else:
            conversation = await self.repository.get(
                conversation_id=conversation_id,
                user_id=user_id,
            )

            if conversation is None:
                raise ValueError("Conversation not found")

            for item in conversation.messages:
                if item.role == "user":
                    history.append(
                        ModelRequest(parts=[UserPromptPart(content=item.content)])
                    )

                elif item.role == "assistant":
                    history.append(
                        ModelResponse(parts=[TextPart(content=item.content)])
                    )

            if conversation.messages and conversation.messages[-1].role == "assistant":
                previous_state = conversation.messages[-1].pipeline_state or {}

        capabilities: list[Capability] = []
        for capability in CAPABILITIES:
            last_state = previous_state.get(capability.name)
            capabilities.append(
                await capability.load(self.db, user_id, last_state, capabilities)
            )

        try:
            async with asyncio.timeout(settings.gemini_chat_timeout_seconds):
                response = await ChatPipeline().run(
                    PipelineContext(
                        message=message,
                        history=history,
                        capabilities=capabilities,
                    )
                )

        except (
            FallbackExceptionGroup,
            ModelAPIError,
            UnexpectedModelBehavior,
            TimeoutError,
        ) as exc:
            logger.warning(
                "AGENT_EXECUTION_FAILED error_type=%s",
                type(exc).__name__,
            )

            response = PipelineResult(message=FALLBACK_MESSAGE, approved=False)

        # A failed turn keeps the previous state, so the user can simply answer again.
        state = response.state if response.approved else previous_state

        await self.repository.add_message(
            conversation_id=conversation.id,
            user_id=user_id,
            role="user",
            content=message,
            external_message_id=external_message_id,
        )

        await self.repository.add_message(
            conversation_id=conversation.id,
            user_id=user_id,
            role="assistant",
            content=response.message,
            response_type=response.response_type,
            pipeline_state=state or None,
        )

        return conversation.id, response.message
