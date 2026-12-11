"""Deterministic rules of the diagnosis proposal: what was collected, what is
missing and the summary. Nothing here is decided by the model."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.capabilities.patients.records import normalize_text

FIELDS = ("patient", "codes", "professional", "date")
LABELS = {
    "patient": "Paciente",
    "codes": "CID",
    "professional": "Profissional",
    "date": "Data",
}


class Step(StrEnum):
    CONFIRM = "confirm"
    """The user was asked whether they want to register a diagnosis."""
    COLLECT = "collect"
    """The user confirmed and is giving the data."""


class Status(StrEnum):
    CONFIRM_INTENT = "confirm_intent"
    COLLECTING = "collecting"
    SUMMARY = "summary"
    CANCELLED = "cancelled"


class Answer(StrEnum):
    YES = "yes"
    NO = "no"
    NONE = "none"


class DiagnosisData(BaseModel):
    """Data the user informed so far."""

    patient_ref: str | None = None
    codes: list[str] = Field(default_factory=list)
    professional: str | None = None
    diagnosed_on: date | None = None

    @property
    def missing(self) -> list[str]:
        values = (self.patient_ref, self.codes, self.professional, self.diagnosed_on)
        return [name for name, value in zip(FIELDS, values, strict=True) if not value]


class Informed(BaseModel):
    """The diagnosis part of an interpretation: what this message informs."""

    model_config = ConfigDict(extra="ignore")

    diagnosis_answer: Answer = Answer.NONE
    diagnosis_codes: list[str] = Field(default_factory=list)
    diagnosis_professional: str | None = None
    diagnosis_date: date | None = None

    @classmethod
    def of(cls, interpretation: BaseModel) -> "Informed":
        return cls.model_validate(interpretation.model_dump())


def normalize_code(code: str) -> str:
    return "".join(code.split()).upper()


def date_written(value: date, text: str) -> bool:
    """Whether the normalized text states this full date: its day, its month (as a
    number or by name) and its year (with four or two digits). Other numbers in the
    message, such as those of a CID code, do not count."""
    words = text.split()
    months = (
        "janeiro", "fevereiro", "marco", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
    )  # fmt: skip
    day = str(value.day) in words or f"{value.day:02d}" in words
    month = (
        str(value.month) in words
        or f"{value.month:02d}" in words
        or months[value.month - 1] in words
    )
    year = str(value.year) in words or f"{value.year % 100:02d}" in words
    return day and month and year


def written_by_user(informed: Informed, message: str) -> Informed:
    """Keep only data the message states: the model may extract, never complete."""
    written = normalize_code(message)
    text = normalize_text(message)
    professional = informed.diagnosis_professional
    return informed.model_copy(
        update={
            "diagnosis_codes": [
                code
                for code in informed.diagnosis_codes
                if normalize_code(code) in written
            ],
            "diagnosis_professional": (
                professional
                if professional and normalize_text(professional) in text
                else None
            ),
            "diagnosis_date": (
                informed.diagnosis_date
                if informed.diagnosis_date
                and date_written(informed.diagnosis_date, text)
                else None
            ),
        }
    )


def merge(
    data: DiagnosisData, informed: Informed, patient_ref: str | None, today: date
) -> tuple[DiagnosisData, list[str]]:
    """Add what this message informs; a future date is rejected."""
    rejected: list[str] = []
    update: dict[str, object] = {}
    if patient_ref is not None:
        update["patient_ref"] = patient_ref
    codes = [normalize_code(c) for c in informed.diagnosis_codes]
    if codes:
        update["codes"] = list(dict.fromkeys(data.codes + codes))
    if informed.diagnosis_professional:
        update["professional"] = informed.diagnosis_professional.strip()
    if informed.diagnosis_date is not None:
        if informed.diagnosis_date > today:
            rejected.append("date")
        else:
            update["diagnosed_on"] = informed.diagnosis_date
    return data.model_copy(update=update), rejected


def render_summary(data: DiagnosisData, patient_name: str) -> str:
    """The summary is written by code, exactly with the data the user informed."""
    assert data.diagnosed_on is not None
    values = {
        "patient": patient_name,
        "codes": ", ".join(data.codes),
        "professional": data.professional or "",
        "date": data.diagnosed_on.strftime("%d/%m/%Y"),
    }
    width = max(len(label) for label in LABELS.values())
    lines = [f"{'Campo'.ljust(width)}  Valor", f"{'-' * width}  {'-' * 5}"]
    lines += [f"{LABELS[name].ljust(width)}  {values[name]}" for name in FIELDS]
    return "```\n" + "\n".join(lines) + "\n```"
