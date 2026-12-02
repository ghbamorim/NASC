from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.child_diagnosis import ChildDiagnosis, DiagnosisStatus
from app.schemas.child_diagnosis import ChildDiagnosisPersist


class ChildDiagnosisRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, data: ChildDiagnosisPersist) -> ChildDiagnosis:
        diagnosis = ChildDiagnosis(**data.model_dump())

        self.db.add(diagnosis)
        await self.db.flush()

        return diagnosis

    async def get(self, diagnosis_id: UUID) -> ChildDiagnosis | None:
        return await self.db.get(ChildDiagnosis, diagnosis_id)

    async def get_active(
        self,
        child_id: UUID,
        condition_id: UUID,
    ) -> ChildDiagnosis | None:
        stmt = select(ChildDiagnosis).where(
            ChildDiagnosis.child_id == child_id,
            ChildDiagnosis.condition_id == condition_id,
            ChildDiagnosis.status == DiagnosisStatus.ACTIVE,
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_by_child(
        self,
        child_id: UUID,
        *,
        status: DiagnosisStatus | None = None,
    ) -> list[ChildDiagnosis]:
        stmt = select(ChildDiagnosis).where(ChildDiagnosis.child_id == child_id)

        if status is not None:
            stmt = stmt.where(ChildDiagnosis.status == status)

        stmt = stmt.order_by(ChildDiagnosis.created_at.desc())

        result = await self.db.execute(stmt)

        return list(result.scalars().all())

    async def update_status(
        self,
        diagnosis: ChildDiagnosis,
        status: DiagnosisStatus,
    ) -> ChildDiagnosis:
        diagnosis.status = status

        await self.db.flush()

        return diagnosis
