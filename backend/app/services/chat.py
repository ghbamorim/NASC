import asyncio
import logging
from datetime import UTC, datetime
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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.dependencies import NascDependencies
from app.agents.nasc import nasc_agent
from app.agents.validators import render_clinical_blocks
from app.core.exceptions import ClinicalBlockError, NotFoundError
from app.core.settings import settings
from app.models.pending_action import (
    PendingAction,
    PendingActionStatus,
    PendingActionType,
)
from app.repositories.conversation import ConversationRepository
from app.repositories.pending_action import PendingActionRepository
from app.schemas.child_diagnosis import (
    ChildDiagnosisCreate,
    ChildDiagnosisRevision,
)
from app.schemas.child_resolution import ClinicalIntent
from app.schemas.clinical_block import ClinicalBlockReason
from app.services.child_diagnosis import ChildDiagnosisService
from app.services.child_resolution import ChildResolutionService
from app.services.clinical_proposal import ClinicalProposalService

logger = logging.getLogger("uvicorn.error")


class AgentClinicalBlockedError(Exception):
    pass


class ChatService:
    def __init__(
        self,
        db: AsyncSession,
        conversation_repository: ConversationRepository | None = None,
    ) -> None:
        self.db = db
        self.repository = conversation_repository or ConversationRepository(db)
        self.pending_action_repository = PendingActionRepository(db)

        self.child_diagnosis_service = ChildDiagnosisService(
            db,
            pending_action_repository=self.pending_action_repository,
            conversation_repository=self.repository,
        )

        self.child_resolution_service = ChildResolutionService(
            self.child_diagnosis_service,
        )

        self.clinical_proposal_service = ClinicalProposalService(
            self.child_diagnosis_service,
        )

    async def get_existing_response(
        self,
        conversation_id: UUID,
        user_id: UUID,
        external_message_id: str,
    ) -> str | None:
        return await self.repository.get_existing_response(
            conversation_id=conversation_id,
            user_id=user_id,
            external_message_id=external_message_id,
        )

    async def _handle_pending_action(
        self,
        user_id: UUID,
        conversation_id: UUID,
        message: str,
    ) -> tuple[str | None, PendingAction | None]:
        command = message.strip().casefold()

        action = await self.pending_action_repository.get_pending(
            user_id,
            conversation_id,
        )

        if action is None:
            if command in {"confirmar", "cancelar"}:
                return "Não há nenhuma proposta pendente.", None

            return None, None

        if action.expires_at <= datetime.now(UTC):
            await self.pending_action_repository.update_status(
                action,
                PendingActionStatus.EXPIRED,
            )

            if command in {"confirmar", "cancelar"}:
                return "A proposta expirou. Solicite uma nova proposta.", None

            return None, None

        if command == "confirmar":
            action_type = action.action

            try:
                await self.child_diagnosis_service.confirm_pending_action(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    action_id=action.id,
                )
            except (NotFoundError, ValueError, IntegrityError):
                return (
                    (
                        "Não foi possível executar a proposta. "
                        "Solicite uma nova proposta."
                    ),
                    None,
                )

            match action_type:
                case PendingActionType.CREATE_DIAGNOSIS:
                    return "Diagnóstico registrado com sucesso.", None

                case PendingActionType.REVISE_DIAGNOSIS:
                    return "Diagnóstico revisado com sucesso.", None

                case PendingActionType.DISCARD_DIAGNOSIS:
                    return "Diagnóstico invalidado com sucesso.", None

        if command == "cancelar":
            try:
                await self.child_diagnosis_service.reject_pending_action(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    action_id=action.id,
                )
            except (NotFoundError, ValueError):
                return "A proposta não está mais disponível.", None

            return "Proposta cancelada.", None

        updated = await self.pending_action_repository.update_status(
            action,
            PendingActionStatus.CANCELLED,
        )

        if updated is None:
            return "A proposta não está mais disponível.", None

        return None, action

    async def _correct_pending_proposal(
        self,
        deps: NascDependencies,
        previous_action: PendingAction,
    ) -> str | None:
        information = deps.clinical_information

        if information.intent != ClinicalIntent.CORRECT_PROPOSAL:
            return None

        if previous_action.child_id not in deps.allowed_child_ids:
            return None

        if information.condition_reference is not None:
            return None

        changes = {
            field_name: value
            for field_name, value in {
                "support_level": information.support_level,
                "diagnosed_at": information.diagnosed_at,
                "source": information.source,
            }.items()
            if value is not None
        }

        if not changes:
            return None

        match previous_action.action:
            case PendingActionType.CREATE_DIAGNOSIS:
                previous_data = ChildDiagnosisCreate.model_validate(
                    previous_action.payload,
                )

                if previous_data.child_id != previous_action.child_id:
                    raise ClinicalBlockError(
                        ClinicalBlockReason.CHILD_UNRESOLVED,
                    )

                data = ChildDiagnosisCreate.model_validate(
                    {
                        **previous_data.model_dump(),
                        **changes,
                    }
                )

                action = await self.child_diagnosis_service.propose_diagnosis(
                    user_id=deps.user_id,
                    conversation_id=deps.conversation_id,
                    data=data,
                )

            case PendingActionType.REVISE_DIAGNOSIS:
                payload = previous_action.payload

                diagnosis_id = UUID(str(payload["diagnosis_id"]))

                diagnosis = await self.child_diagnosis_service.get_diagnosis(
                    diagnosis_id=diagnosis_id,
                    user_id=deps.user_id,
                )

                if diagnosis.child_id != previous_action.child_id:
                    raise ClinicalBlockError(
                        ClinicalBlockReason.CHILD_UNRESOLVED,
                    )

                previous_data = ChildDiagnosisRevision.model_validate(
                    payload.get("data", payload),
                )

                data = ChildDiagnosisRevision.model_validate(
                    {
                        **previous_data.model_dump(),
                        **changes,
                    }
                )

                action = await self.child_diagnosis_service.propose_diagnosis_revision(
                    user_id=deps.user_id,
                    conversation_id=deps.conversation_id,
                    diagnosis_id=diagnosis_id,
                    data=data,
                )

            case PendingActionType.DISCARD_DIAGNOSIS:
                return None

        logger.info("CLINICAL_PROPOSAL_CORRECTED")

        return await self.clinical_proposal_service.render(action)

    async def _run_agent(
        self,
        user_id: UUID,
        conversation_id: UUID,
        message: str,
        history: list[ModelMessage],
        previous_action: PendingAction | None = None,
    ) -> str:
        deps: NascDependencies | None = None

        try:
            async with self.db.begin_nested():
                async with asyncio.timeout(
                    settings.gemini_chat_timeout_seconds,
                ):
                    resolution = await self.child_resolution_service.resolve(
                        user_id=user_id,
                        message=message,
                        previous_child_id=(
                            previous_action.child_id
                            if previous_action is not None
                            else None
                        ),
                    )

                    deps = NascDependencies(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        child_diagnosis_service=self.child_diagnosis_service,
                        allowed_child_ids=resolution.allowed_child_ids,
                        clinical_information=resolution.clinical_information,
                        condition_id=resolution.condition_id,
                        clinical_blocks=set(resolution.clinical_blocks),
                    )

                    if (
                        deps.clinical_information.intent
                        == ClinicalIntent.CORRECT_PROPOSAL
                        and previous_action is None
                    ):
                        return "Não há nenhuma proposta disponível para correção."

                    if deps.has_clinical_blocks():
                        if ClinicalBlockReason.CHILD_UNRESOLVED in deps.clinical_blocks:
                            children = await self.child_diagnosis_service.get_children(
                                user_id,
                            )

                            deps.record_tool_result(
                                "list_children",
                                [
                                    {
                                        "id": str(child.id),
                                        "name": child.name,
                                        "nickname": child.nickname,
                                    }
                                    for child in children
                                ],
                            )

                        raise AgentClinicalBlockedError(
                            render_clinical_blocks(deps),
                        )

                    if (
                        deps.clinical_information.intent
                        == ClinicalIntent.CORRECT_PROPOSAL
                    ):
                        if previous_action is not None:
                            corrected_response = await self._correct_pending_proposal(
                                deps,
                                previous_action,
                            )

                            if corrected_response is not None:
                                return corrected_response

                        return (
                            "Não foi possível corrigir a proposta com segurança. "
                            "Solicite uma nova proposta com os dados corretos."
                        )

                    result = await nasc_agent.run(
                        message,
                        message_history=history,
                        deps=deps,
                    )

                if deps.has_clinical_blocks():
                    raise AgentClinicalBlockedError(
                        render_clinical_blocks(deps),
                    )

                action = await self.pending_action_repository.get_pending(
                    user_id,
                    conversation_id,
                )

                if action is not None:
                    return await self.clinical_proposal_service.render(
                        action,
                    )

                return result.output.message

        except AgentClinicalBlockedError as exc:
            logger.warning("AGENT_CLINICAL_BLOCKED")
            return str(exc)

        except ClinicalBlockError as exc:
            logger.warning(
                "CLINICAL_OPERATION_BLOCKED reason=%s",
                exc.reason.value,
            )

            if deps is not None:
                deps.record_clinical_block(exc.reason)
                return render_clinical_blocks(deps)

            return (
                "Não foi possível executar a operação clínica "
                "com segurança. Por favor, esclareça sua solicitação."
            )

        except (NotFoundError, ValueError, IntegrityError):
            logger.warning("CLINICAL_OPERATION_FAILED")

            return (
                "Não foi possível preparar a proposta clínica. "
                "Por favor, solicite uma nova proposta."
            )

        except UnexpectedModelBehavior:
            logger.warning("AGENT_UNEXPECTED_BEHAVIOR")

            if deps is not None and deps.has_clinical_blocks():
                return render_clinical_blocks(deps)

            return (
                "Não consegui gerar uma resposta confiável "
                "para sua solicitação. Por favor, tente novamente."
            )

        except FallbackExceptionGroup:
            logger.warning("AGENT_MODEL_FALLBACK_EXHAUSTED")

            if deps is not None and deps.has_clinical_blocks():
                return render_clinical_blocks(deps)

            return (
                "Não consegui processar sua solicitação no momento. "
                "Por favor, tente novamente."
            )

        except ModelAPIError:
            logger.warning("AGENT_MODEL_API_ERROR")

            if deps is not None and deps.has_clinical_blocks():
                return render_clinical_blocks(deps)

            return (
                "Não consegui processar sua solicitação no momento. "
                "Por favor, tente novamente."
            )

        except TimeoutError:
            logger.warning("AGENT_TIMEOUT")

            if deps is not None and deps.has_clinical_blocks():
                return render_clinical_blocks(deps)

            return (
                "Não consegui responder dentro do tempo disponível. "
                "Por favor, tente novamente."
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
                        ModelRequest(
                            parts=[
                                UserPromptPart(content=item.content),
                            ],
                        )
                    )
                elif item.role == "assistant":
                    history.append(
                        ModelResponse(
                            parts=[
                                TextPart(content=item.content),
                            ],
                        )
                    )

        response, previous_action = await self._handle_pending_action(
            user_id=user_id,
            conversation_id=conversation.id,
            message=message,
        )

        if response is None:
            response = await self._run_agent(
                user_id=user_id,
                conversation_id=conversation.id,
                message=message,
                history=history,
                previous_action=previous_action,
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
            content=response,
        )

        return conversation.id, response
