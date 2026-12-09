from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.clinical_condition import ClinicalConditionResponse
from app.schemas.user import UserResponse


class PatientConditionResponse(BaseModel):
    condition: ClinicalConditionResponse
    created_by: UserResponse | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
