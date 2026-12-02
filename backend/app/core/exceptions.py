from app.schemas.clinical_block import ClinicalBlockReason


class NotFoundError(Exception):
    def __init__(self, resource: str) -> None:
        self.resource = resource
        super().__init__(f"{resource} not found")


class AudioProcessingError(Exception):
    pass


class ClinicalBlockError(ValueError):
    def __init__(self, reason: ClinicalBlockReason) -> None:
        self.reason = reason
        super().__init__(reason.value)
