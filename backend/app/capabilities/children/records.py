import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.child import Child, Sex
from app.repositories.child_user import ChildUserRepository


class ChildRecord(BaseModel):
    """Registered child data exposed to agents. Never carries database identifiers."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ref: str
    name: str
    nickname: str | None
    birth_date: date
    age: int
    sex: Sex | None


def _age(birth_date: date, today: date) -> int:
    return (
        today.year
        - birth_date.year
        - ((today.month, today.day) < (birth_date.month, birth_date.day))
    )


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(c for c in normalized if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in without_accents).split())


@dataclass(frozen=True)
class RegisteredChildren:
    """Authoritative children of the user, loaded from the database for one turn."""

    records: tuple[ChildRecord, ...]
    ids: dict[str, UUID]

    @classmethod
    def from_children(
        cls, children: list[Child], today: date | None = None
    ) -> "RegisteredChildren":
        today = today or date.today()
        ordered = sorted(children, key=lambda c: (c.birth_date, c.name, str(c.id)))
        records: list[ChildRecord] = []
        ids: dict[str, UUID] = {}
        for index, child in enumerate(ordered, start=1):
            ref = f"child_{index}"
            ids[ref] = child.id
            records.append(
                ChildRecord(
                    ref=ref,
                    name=child.name,
                    nickname=child.nickname,
                    birth_date=child.birth_date,
                    age=_age(child.birth_date, today),
                    sex=child.sex,
                )
            )
        return cls(records=tuple(records), ids=ids)

    @property
    def refs(self) -> list[str]:
        return [record.ref for record in self.records]

    def get(self, ref: str) -> ChildRecord:
        return next(record for record in self.records if record.ref == ref)

    def ref_of(self, child_id: UUID) -> str | None:
        return next((ref for ref, id_ in self.ids.items() if id_ == child_id), None)

    def named_in(self, text: str) -> set[str]:
        """Refs of registered children whose name or nickname appears in the text.

        Besides full name and nickname, any single name token (e.g. "Beatriz") counts
        when it belongs to only one registered child. Shared tokens ("Ana", a common
        surname) are left to the judge. Longer terms are matched first and consume
        their words, so "Alex Teste 2" does not also count as "Alex Teste".
        """
        words = normalize_text(text).split()
        tokens = [set(normalize_text(r.name).split()) for r in self.records]
        candidates: list[tuple[list[str], str]] = []
        for index, record in enumerate(self.records):
            others = set().union(*(t for i, t in enumerate(tokens) if i != index))
            terms = {normalize_text(record.name)}
            if record.nickname:
                terms.add(normalize_text(record.nickname))
            terms |= {t for t in tokens[index] - others if len(t) >= 3}
            candidates += [(term.split(), record.ref) for term in terms if term]
        candidates.sort(key=lambda candidate: len(candidate[0]), reverse=True)

        used = [False] * len(words)
        found: set[str] = set()
        for term, ref in candidates:
            size = len(term)
            for start in range(len(words) - size + 1):
                span = range(start, start + size)
                if words[start : start + size] == term and not any(
                    used[i] for i in span
                ):
                    for i in span:
                        used[i] = True
                    found.add(ref)
        return found

    def redact(self, text: str) -> str:
        """Replace registered names and nicknames with a neutral placeholder."""
        terms = {r.name for r in self.records} | {
            r.nickname for r in self.records if r.nickname
        }
        terms |= {
            part for r in self.records for part in r.name.split() if len(part) >= 3
        }
        for term in sorted(terms, key=len, reverse=True):
            pattern = r"\b" + re.escape(term) + r"\b"
            text = re.sub(pattern, "[criança]", text, flags=re.IGNORECASE)
        return text

    def describe(self, ref: str) -> str:
        record = self.get(ref)
        nickname = (
            f" ({record.nickname})"
            if record.nickname
            and normalize_text(record.nickname) != normalize_text(record.name)
            else ""
        )
        unit = "ano" if record.age == 1 else "anos"
        return f"{record.name}{nickname}, {record.age} {unit}"


async def list_children(db: AsyncSession, user_id: UUID) -> RegisteredChildren:
    """Load the children currently linked to the user. Called by code on every turn."""
    children = await ChildUserRepository(db).get_children_by_user(user_id)
    return RegisteredChildren.from_children(children)
