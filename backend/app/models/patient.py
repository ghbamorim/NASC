from datetime import date
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Date, Enum, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Sex(StrEnum):
    MALE = "male"
    FEMALE = "female"


class RaceColor(StrEnum):
    WHITE = "white"
    BLACK = "black"
    BROWN = "brown"
    YELLOW = "yellow"
    INDIGENOUS = "indigenous"


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255))
    birth_date: Mapped[date] = mapped_column(Date)
    nickname: Mapped[str | None] = mapped_column(String(100))
    sex: Mapped[Sex | None] = mapped_column(Enum(Sex))
    race_color: Mapped[RaceColor | None] = mapped_column(Enum(RaceColor))
