from enum import StrEnum


class ClinicalBlockReason(StrEnum):
    CHILD_UNRESOLVED = "child_unresolved"
    CONDITION_NOT_FOUND = "condition_not_found"
    INVALID_SUPPORT_LEVEL = "invalid_support_level"
    INVALID_DIAGNOSIS_DATE = "invalid_diagnosis_date"
    DUPLICATE_DIAGNOSIS = "duplicate_diagnosis"
    CLINICAL_INTENT_MISMATCH = "clinical_intent_mismatch"
    CLINICAL_INFORMATION_MISMATCH = "clinical_information_mismatch"
