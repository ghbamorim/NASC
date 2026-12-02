import asyncio
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from app.agents.child_resolver import child_resolver_agent
from app.core.settings import settings
from app.models.child import Child
from app.schemas.child_resolution import (
    ChildReferenceType,
    ChildResolution,
    ClinicalInformation,
    ClinicalIntent,
)
from app.schemas.clinical_block import ClinicalBlockReason
from app.services.child_diagnosis import ChildDiagnosisService

logger = logging.getLogger("uvicorn.error")


CONDITION_ALIASES: dict[str, frozenset[str]] = {
    "ASD": frozenset(
        {
            "asd",
            "tea",
            "autismo",
            "transtorno do espectro autista",
        }
    ),
    "ADHD": frozenset(
        {
            "adhd",
            "tdah",
            "transtorno de deficit de atencao e hiperatividade",
            "transtorno do deficit de atencao com hiperatividade",
        }
    ),
    "EPILEPSY": frozenset(
        {
            "epilepsia",
            "epilepsy",
        }
    ),
    "ID": frozenset(
        {
            "id",
            "deficiencia intelectual",
            "intellectual disability",
        }
    ),
}


@dataclass(frozen=True, slots=True)
class ResolvedChildContext:
    allowed_child_ids: frozenset[UUID] = field(
        default_factory=frozenset,
    )
    clinical_information: ClinicalInformation = field(
        default_factory=ClinicalInformation,
    )
    condition_id: UUID | None = None
    clinical_blocks: frozenset[ClinicalBlockReason] = field(
        default_factory=frozenset,
    )


class ChildResolutionService:
    def __init__(
        self,
        child_diagnosis_service: ChildDiagnosisService,
    ) -> None:
        self.child_diagnosis_service = child_diagnosis_service

    @staticmethod
    def normalize(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", value)

        normalized = "".join(
            character
            for character in normalized
            if not unicodedata.combining(character)
        )

        return " ".join(normalized.casefold().split())

    @classmethod
    def contains_reference(
        cls,
        message: str,
        reference: str,
    ) -> bool:
        normalized_message = cls.normalize(message)
        normalized_reference = cls.normalize(reference)

        if not normalized_reference:
            return False

        pattern = rf"(?<!\w){re.escape(normalized_reference)}(?!\w)"

        return re.search(pattern, normalized_message) is not None

    def resolve_child_ids(
        self,
        children: list[Child],
        resolution: ChildResolution,
        message: str,
        previous_child_id: UUID | None,
    ) -> frozenset[UUID]:
        match resolution.reference_type:
            case ChildReferenceType.EXPLICIT:
                reference = resolution.reference

                if not reference or not self.contains_reference(
                    message,
                    reference,
                ):
                    logger.warning("CHILD_REFERENCE_INVALID")
                    return frozenset()

                normalized_reference = self.normalize(reference)

                matches = {
                    child.id
                    for child in children
                    if normalized_reference
                    in {
                        self.normalize(child.name),
                        self.normalize(child.nickname or ""),
                    }
                }

                if len(matches) != 1:
                    logger.warning("CHILD_REFERENCE_UNRESOLVED")
                    return frozenset()

                return frozenset(matches)

            case ChildReferenceType.IMPLICIT:
                if resolution.reference is not None:
                    return frozenset()

                if (
                    resolution.clinical_information.intent
                    != ClinicalIntent.CORRECT_PROPOSAL
                ):
                    return frozenset()

                if previous_child_id is None:
                    return frozenset()

                if any(child.id == previous_child_id for child in children):
                    return frozenset({previous_child_id})

                return frozenset()

            case ChildReferenceType.AMBIGUOUS | ChildReferenceType.NONE:
                return frozenset()

    async def resolve(
        self,
        user_id: UUID,
        message: str,
        previous_child_id: UUID | None = None,
    ) -> ResolvedChildContext:
        children = await self.child_diagnosis_service.get_children(
            user_id,
        )

        async with asyncio.timeout(
            settings.gemini_chat_timeout_seconds,
        ):
            result = await child_resolver_agent.run(message)

        resolution = result.output
        information = resolution.clinical_information

        logger.info(
            "CHILD_REFERENCE_TYPE %s",
            resolution.reference_type.value,
        )

        logger.info(
            "CLINICAL_INTENT %s",
            information.intent.value,
        )

        allowed_child_ids = self.resolve_child_ids(
            children=children,
            resolution=resolution,
            message=message,
            previous_child_id=previous_child_id,
        )

        clinical_blocks: set[ClinicalBlockReason] = set()
        condition_id: UUID | None = None

        if information.intent != ClinicalIntent.NONE:
            if not allowed_child_ids:
                clinical_blocks.add(
                    ClinicalBlockReason.CHILD_UNRESOLVED,
                )

            if information.condition_reference is not None:
                condition_reference = information.condition_reference

                conditions = (
                    await self.child_diagnosis_service.get_clinical_conditions()
                )

                normalized_reference = self.normalize(
                    condition_reference,
                )

                matches = [
                    condition
                    for condition in conditions
                    if normalized_reference
                    in {
                        self.normalize(condition.code),
                        self.normalize(condition.name),
                        *CONDITION_ALIASES.get(
                            condition.code,
                            frozenset(),
                        ),
                    }
                ]

                if len(matches) != 1 or not self.contains_reference(
                    message,
                    condition_reference,
                ):
                    clinical_blocks.add(
                        ClinicalBlockReason.CONDITION_NOT_FOUND,
                    )
                else:
                    condition = matches[0]
                    condition_id = condition.id

                    if (
                        information.intent
                        in {
                            ClinicalIntent.CREATE,
                            ClinicalIntent.REVISE,
                            ClinicalIntent.CORRECT_PROPOSAL,
                        }
                        and information.support_level is not None
                        and condition.code != "ASD"
                    ):
                        clinical_blocks.add(
                            ClinicalBlockReason.INVALID_SUPPORT_LEVEL,
                        )

            if (
                information.intent
                in {
                    ClinicalIntent.CREATE,
                    ClinicalIntent.REVISE,
                    ClinicalIntent.CORRECT_PROPOSAL,
                }
                and information.diagnosed_at is not None
                and information.diagnosed_at > date.today()
            ):
                clinical_blocks.add(
                    ClinicalBlockReason.INVALID_DIAGNOSIS_DATE,
                )

        for reason in clinical_blocks:
            logger.warning(
                "CLINICAL_CONTEXT_BLOCKED reason=%s",
                reason.value,
            )

        return ResolvedChildContext(
            allowed_child_ids=allowed_child_ids,
            clinical_information=information,
            condition_id=condition_id,
            clinical_blocks=frozenset(clinical_blocks),
        )
