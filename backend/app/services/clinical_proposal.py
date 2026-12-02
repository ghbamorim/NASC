from uuid import UUID

from app.core.exceptions import NotFoundError
from app.models.child_diagnosis import DiagnosisSource, SupportLevel
from app.models.pending_action import PendingAction, PendingActionType
from app.schemas.child_diagnosis import (
    BaseChildDiagnosis,
    ChildDiagnosisCreate,
    ChildDiagnosisRevision,
)
from app.services.child_diagnosis import ChildDiagnosisService


class ClinicalProposalService:
    def __init__(
        self,
        child_diagnosis_service: ChildDiagnosisService,
    ) -> None:
        self.diagnosis_service = child_diagnosis_service

    async def render(self, action: PendingAction) -> str:
        children = await self.diagnosis_service.get_children(action.user_id)

        child = next(
            (child for child in children if child.id == action.child_id),
            None,
        )

        if child is None:
            raise NotFoundError("Child")

        match action.action:
            case PendingActionType.CREATE_DIAGNOSIS:
                title = "Proposta de registro clínico"
                data = ChildDiagnosisCreate.model_validate(action.payload)

                if data.child_id != action.child_id:
                    raise ValueError("Invalid child reference")

                condition_id = data.condition_id

            case PendingActionType.REVISE_DIAGNOSIS:
                title = "Proposta de revisão clínica"
                diagnosis = await self.diagnosis_service.get_diagnosis(
                    UUID(action.payload["diagnosis_id"]),
                    action.user_id,
                )

                if diagnosis.child_id != action.child_id:
                    raise ValueError("Invalid child reference")

                condition_id = diagnosis.condition_id
                data = ChildDiagnosisRevision.model_validate(action.payload)

            case PendingActionType.DISCARD_DIAGNOSIS:
                title = "Proposta de invalidação clínica"
                diagnosis = await self.diagnosis_service.get_diagnosis(
                    UUID(action.payload["diagnosis_id"]),
                    action.user_id,
                )

                if diagnosis.child_id != action.child_id:
                    raise ValueError("Invalid child reference")

                condition_id = diagnosis.condition_id
                data = BaseChildDiagnosis.model_validate(
                    diagnosis,
                    from_attributes=True,
                )

        condition = await self.diagnosis_service.validate_clinical_data(
            condition_id,
            data,
        )

        condition_names = {
            "ASD": "Transtorno do espectro autista",
            "ADHD": "Transtorno do déficit de atenção e hiperatividade",
            "EPILEPSY": "Epilepsia",
            "ID": "Deficiência intelectual",
        }

        support_levels = {
            SupportLevel.LEVEL_1: "1",
            SupportLevel.LEVEL_2: "2",
            SupportLevel.LEVEL_3: "3",
        }

        sources = {
            DiagnosisSource.CAREGIVER_REPORT: "Relato do cuidador",
            DiagnosisSource.PROFESSIONAL_ASSESSMENT: (
                "Avaliação profissional relatada pelo cuidador"
            ),
        }

        condition_name = condition_names.get(
            condition.code,
            condition.name,
        )

        diagnosed_at = (
            data.diagnosed_at.strftime("%d/%m/%Y")
            if data.diagnosed_at is not None
            else "Não informada"
        )

        lines = [
            f"{title}:",
            "",
            f"Criança: {child.name}",
            f"Condição: {condition_name}",
        ]

        if condition.code == "ASD":
            support_level = (
                support_levels[data.support_level]
                if data.support_level is not None
                else "Não informado"
            )

            lines.append(f"Nível de suporte: {support_level}")

        lines.extend(
            [
                f"Data do diagnóstico: {diagnosed_at}",
                f"Origem: {sources[data.source]}",
                "",
            ]
        )

        if action.action == PendingActionType.DISCARD_DIAGNOSIS:
            lines.extend(
                [
                    "O registro será invalidado, mas permanecerá no histórico.",
                    "",
                ]
            )

        lines.extend(
            [
                "Responda Confirmar para executar ou Cancelar para rejeitar.",
                "Você também pode corrigir as informações.",
            ]
        )

        return "\n".join(lines)
