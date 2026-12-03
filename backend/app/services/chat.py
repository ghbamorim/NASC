import asyncio
import logging
from uuid import UUID

from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.dependencies import AgentDependencies
from app.agents.nasc import nasc_agent
from app.core.settings import settings
from app.repositories.conversation import ConversationRepository
from app.schemas.agent_response import AgentResponse, AgentResponseType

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
                    content = (
                        item.content
                        if item.response_type == AgentResponseType.GENERAL
                        else (
                            "Previous response omitted. "
                            "Retrieve current authorized data when needed."
                        )
                    )

                    history.append(ModelResponse(parts=[TextPart(content=content)]))

        deps = AgentDependencies(
            db=self.db,
            user_id=user_id,
        )

        try:
            async with asyncio.timeout(settings.gemini_chat_timeout_seconds):
                result = await nasc_agent.run(
                    message,
                    message_history=history,
                    deps=deps,
                )

            response = result.output

        except UnexpectedModelBehavior as exc:
            logger.warning(
                "AGENT_UNEXPECTED_BEHAVIOR error_type=%s",
                type(exc).__name__,
            )

            response = AgentResponse(
                type=AgentResponseType.GENERAL,
                message=(
                    "Não consegui gerar uma resposta confiável "
                    "neste momento. Por favor, tente novamente."
                ),
            )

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
            response_type=response.type.value,
        )

        return conversation.id, response.message
