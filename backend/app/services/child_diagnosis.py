from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ClinicalBlockError, NotFoundError
from app.models.child import Child
from app.models.child_diagnosis import ChildDiagnosis, DiagnosisStatus
from app.models.clinical_condition import ClinicalCondition
from app.models.pending_action import (
    PendingAction,
    PendingActionStatus,
    PendingActionType,
)
from app.repositories.child_diagnosis import ChildDiagnosisRepository
from app.repositories.child_user import ChildUserRepository
from app.repositories.clinical_condition import ClinicalConditionRepository
from app.repositories.conversation import ConversationRepository
from app.repositories.pending_action import PendingActionRepository
from app.schemas.child_diagnosis import (
    BaseChildDiagnosis,
    ChildDiagnosisCreate,
    ChildDiagnosisPersist,
    ChildDiagnosisRevision,
)
from app.schemas.clinical_block import ClinicalBlockReason
from app.schemas.pending_action import PendingActionCreate


class ChildDiagnosisService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        child_diagnosis_repository: ChildDiagnosisRepository | None = None,
        clinical_condition_repository: ClinicalConditionRepository | None = None,
        pending_action_repository: PendingActionRepository | None = None,
        child_user_repository: ChildUserRepository | None = None,
        conversation_repository: ConversationRepository | None = None,
    ) -> None:
        self.db = db
        self.child_diagnosis_repository = (
            child_diagnosis_repository or ChildDiagnosisRepository(db)
        )
        self.clinical_condition_repository = (
            clinical_condition_repository or ClinicalConditionRepository(db)
        )
        self.pending_action_repository = (
            pending_action_repository or PendingActionRepository(db)
        )
        self.child_user_repository = child_user_repository or ChildUserRepository(db)
        self.conversation_repository = (
            conversation_repository or ConversationRepository(db)
        )

    async def validate_child_access(
        self,
        child_id: UUID,
        user_id: UUID,
    ) -> None:
        child_user = await self.child_user_repository.get(child_id, user_id)

        if child_user is None:
            raise ClinicalBlockError(
                ClinicalBlockReason.CHILD_UNRESOLVED,
            )

    async def get_children(self, user_id: UUID) -> list[Child]:
        return await self.child_user_repository.get_children_by_user(user_id)

    async def get_clinical_conditions(self) -> list[ClinicalCondition]:
        return await self.clinical_condition_repository.get_all()

    async def get_child_diagnoses(
        self,
        child_id: UUID,
        user_id: UUID,
        status: DiagnosisStatus | None = DiagnosisStatus.ACTIVE,
    ) -> list[ChildDiagnosis]:
        await self.validate_child_access(child_id, user_id)

        return await self.child_diagnosis_repository.get_by_child(
            child_id,
            status=status,
        )

    async def get_diagnosis(
        self,
        diagnosis_id: UUID,
        user_id: UUID,
    ) -> ChildDiagnosis:
        diagnosis = await self.child_diagnosis_repository.get(diagnosis_id)

        if diagnosis is None:
            raise NotFoundError("Diagnosis")

        await self.validate_child_access(diagnosis.child_id, user_id)

        return diagnosis

    async def validate_clinical_data(
        self,
        condition_id: UUID,
        data: BaseChildDiagnosis,
    ) -> ClinicalCondition:
        condition = await self.clinical_condition_repository.get(condition_id)

        if condition is None:
            raise ClinicalBlockError(
                ClinicalBlockReason.CONDITION_NOT_FOUND,
            )

        if data.support_level is not None and condition.code != "ASD":
            raise ClinicalBlockError(
                ClinicalBlockReason.INVALID_SUPPORT_LEVEL,
            )

        if data.diagnosed_at is not None and data.diagnosed_at > date.today():
            raise ClinicalBlockError(
                ClinicalBlockReason.INVALID_DIAGNOSIS_DATE,
            )

        return condition

    async def validate_conversation_access(
        self,
        conversation_id: UUID,
        user_id: UUID,
    ) -> None:
        conversation = await self.conversation_repository.get(
            conversation_id,
            user_id,
        )

        if conversation is None:
            raise NotFoundError("Conversation")

    async def _create_pending_action(
        self,
        user_id: UUID,
        child_id: UUID,
        conversation_id: UUID,
        action: PendingActionType,
        payload: dict[str, Any],
    ) -> PendingAction:
        await self.validate_conversation_access(conversation_id, user_id)
        await self.validate_child_access(child_id, user_id)

        now = datetime.now(UTC)

        existing = await self.pending_action_repository.get_pending(
            user_id,
            conversation_id,
        )

        if existing is not None:
            status = (
                PendingActionStatus.EXPIRED
                if existing.expires_at <= now
                else PendingActionStatus.CANCELLED
            )

            updated = await self.pending_action_repository.update_status(
                existing,
                status,
            )

            if updated is None:
                raise ValueError("Pending action is no longer available")

        data = PendingActionCreate(
            user_id=user_id,
            child_id=child_id,
            conversation_id=conversation_id,
            action=action,
            payload=payload,
            expires_at=now + timedelta(minutes=30),
        )

        return await self.pending_action_repository.create(data)

    async def propose_diagnosis(
        self,
        user_id: UUID,
        conversation_id: UUID,
        data: ChildDiagnosisCreate,
    ) -> PendingAction:
        await self.validate_child_access(data.child_id, user_id)
        await self.validate_clinical_data(data.condition_id, data)

        existing = await self.child_diagnosis_repository.get_active(
            data.child_id,
            data.condition_id,
        )

        if existing is not None:
            raise ClinicalBlockError(
                ClinicalBlockReason.DUPLICATE_DIAGNOSIS,
            )

        return await self._create_pending_action(
            user_id=user_id,
            child_id=data.child_id,
            conversation_id=conversation_id,
            action=PendingActionType.CREATE_DIAGNOSIS,
            payload=data.model_dump(mode="json"),
        )

    async def propose_diagnosis_revision(
        self,
        user_id: UUID,
        conversation_id: UUID,
        diagnosis_id: UUID,
        data: ChildDiagnosisRevision,
    ) -> PendingAction:
        diagnosis = await self.get_diagnosis(diagnosis_id, user_id)

        if diagnosis.status != DiagnosisStatus.ACTIVE:
            raise ValueError("Only active diagnoses can be revised")

        await self.validate_clinical_data(diagnosis.condition_id, data)

        return await self._create_pending_action(
            user_id=user_id,
            child_id=diagnosis.child_id,
            conversation_id=conversation_id,
            action=PendingActionType.REVISE_DIAGNOSIS,
            payload={
                "diagnosis_id": str(diagnosis_id),
                **data.model_dump(mode="json"),
            },
        )

    async def propose_diagnosis_discard(
        self,
        user_id: UUID,
        conversation_id: UUID,
        diagnosis_id: UUID,
    ) -> PendingAction:
        diagnosis = await self.get_diagnosis(diagnosis_id, user_id)

        if diagnosis.status != DiagnosisStatus.ACTIVE:
            raise ValueError("Only active diagnoses can be discarded")

        return await self._create_pending_action(
            user_id=user_id,
            child_id=diagnosis.child_id,
            conversation_id=conversation_id,
            action=PendingActionType.DISCARD_DIAGNOSIS,
            payload={"diagnosis_id": str(diagnosis_id)},
        )

    async def reject_pending_action(
        self,
        user_id: UUID,
        conversation_id: UUID,
        action_id: UUID,
    ) -> PendingAction:
        await self.validate_conversation_access(conversation_id, user_id)

        action = await self.pending_action_repository.get_pending(
            user_id,
            conversation_id,
        )

        if action is None or action.id != action_id:
            raise NotFoundError("Pending action")

        status = (
            PendingActionStatus.EXPIRED
            if action.expires_at <= datetime.now(UTC)
            else PendingActionStatus.REJECTED
        )

        updated = await self.pending_action_repository.update_status(
            action,
            status,
        )

        if updated is None:
            raise ValueError("Pending action is no longer available")

        return updated

    async def confirm_pending_action(
        self,
        user_id: UUID,
        conversation_id: UUID,
        action_id: UUID,
    ) -> ChildDiagnosis:
        await self.validate_conversation_access(
            conversation_id,
            user_id,
        )

        async with self.db.begin_nested():
            action = await self.pending_action_repository.consume(
                action_id=action_id,
                user_id=user_id,
                conversation_id=conversation_id,
                now=datetime.now(UTC),
            )

            if action is None:
                raise ValueError("Pending action is no longer available")

            await self.validate_child_access(action.child_id, user_id)

            match action.action:
                case PendingActionType.CREATE_DIAGNOSIS:
                    return await self._execute_create(action)

                case PendingActionType.REVISE_DIAGNOSIS:
                    return await self._execute_revision(action)

                case PendingActionType.DISCARD_DIAGNOSIS:
                    return await self._execute_discard(action)

                case _:
                    raise ValueError("Unsupported pending action")

    async def _execute_create(
        self,
        action: PendingAction,
    ) -> ChildDiagnosis:
        data = ChildDiagnosisCreate.model_validate(action.payload)

        if data.child_id != action.child_id:
            raise ValueError("Invalid child reference")

        await self.validate_clinical_data(data.condition_id, data)

        existing = await self.child_diagnosis_repository.get_active(
            data.child_id,
            data.condition_id,
        )

        if existing is not None:
            raise ClinicalBlockError(
                ClinicalBlockReason.DUPLICATE_DIAGNOSIS,
            )

        persist = ChildDiagnosisPersist(
            **data.model_dump(),
            reported_by=action.user_id,
        )

        return await self.child_diagnosis_repository.create(persist)

    async def _execute_revision(
        self,
        action: PendingAction,
    ) -> ChildDiagnosis:
        diagnosis_id = UUID(action.payload["diagnosis_id"])
        data = ChildDiagnosisRevision.model_validate(action.payload)

        diagnosis = await self.get_diagnosis(
            diagnosis_id,
            action.user_id,
        )

        if diagnosis.child_id != action.child_id:
            raise ValueError("Invalid child reference")

        if diagnosis.status != DiagnosisStatus.ACTIVE:
            raise ValueError("Only active diagnoses can be revised")

        await self.validate_clinical_data(diagnosis.condition_id, data)

        await self.child_diagnosis_repository.update_status(
            diagnosis,
            DiagnosisStatus.SUPERSEDED,
        )

        persist = ChildDiagnosisPersist(
            **data.model_dump(),
            child_id=diagnosis.child_id,
            condition_id=diagnosis.condition_id,
            reported_by=action.user_id,
            supersedes_id=diagnosis.id,
        )

        return await self.child_diagnosis_repository.create(persist)

    async def _execute_discard(
        self,
        action: PendingAction,
    ) -> ChildDiagnosis:
        diagnosis_id = UUID(action.payload["diagnosis_id"])

        diagnosis = await self.get_diagnosis(
            diagnosis_id,
            action.user_id,
        )

        if diagnosis.child_id != action.child_id:
            raise ValueError("Invalid child reference")

        if diagnosis.status != DiagnosisStatus.ACTIVE:
            raise ValueError("Only active diagnoses can be discarded")

        return await self.child_diagnosis_repository.update_status(
            diagnosis,
            DiagnosisStatus.DISCARDED,
        )
