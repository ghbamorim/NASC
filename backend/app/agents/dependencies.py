from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from app.schemas.child_resolution import ClinicalInformation
from app.schemas.clinical_block import ClinicalBlockReason
from app.services.child_diagnosis import ChildDiagnosisService


@dataclass(frozen=True, slots=True)
class NascDependencies:
    user_id: UUID
    conversation_id: UUID
    child_diagnosis_service: ChildDiagnosisService

    allowed_child_ids: frozenset[UUID] = field(
        default_factory=frozenset,
    )

    clinical_information: ClinicalInformation = field(
        default_factory=ClinicalInformation,
    )

    condition_id: UUID | None = None

    tool_results: dict[str, Any] = field(default_factory=dict)
    clinical_blocks: set[ClinicalBlockReason] = field(default_factory=set)

    def is_child_allowed(
        self,
        child_id: UUID,
    ) -> bool:
        return child_id in self.allowed_child_ids

    def record_tool_result(
        self,
        tool_name: str,
        result: Any,
    ) -> None:
        self.tool_results[tool_name] = result

    def was_tool_executed(
        self,
        tool_name: str,
    ) -> bool:
        return tool_name in self.tool_results

    def get_tool_result(
        self,
        tool_name: str,
    ) -> Any:
        return self.tool_results[tool_name]

    def record_clinical_block(
        self,
        reason: ClinicalBlockReason,
    ) -> None:
        self.clinical_blocks.add(reason)

    def has_clinical_blocks(self) -> bool:
        return bool(self.clinical_blocks)

    def get_clinical_blocks(self) -> frozenset[ClinicalBlockReason]:
        return frozenset(self.clinical_blocks)
