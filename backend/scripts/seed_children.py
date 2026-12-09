"""Seed a sample child linked to the oldest administrator.

The child is matched by name and birth date, so running the seed again neither
duplicates it nor changes an existing record; a missing link is created.
"""

import asyncio
from datetime import date

from sqlalchemy import select

from app.core.dependencies.database import SessionLocal
from app.models.child import Child, Sex
from app.models.user import User
from app.schemas.child import ChildCreate
from app.services.child import ChildService

CHILDREN = [
    ChildCreate(
        name="George Benício Barros de Souza",
        birth_date=date(2020, 3, 18),
        nickname="Benício",
        sex=Sex.MALE,
        race_color=None,
    ),
]


async def seed_children() -> None:
    async with SessionLocal() as db, db.begin():
        admin = await db.scalar(
            select(User).where(User.is_admin).order_by(User.created_at).limit(1)
        )
        if admin is None:
            print("No administrator found; run scripts/bootstrap_admin.py first.")
            return

        service = ChildService(db)
        for data in CHILDREN:
            child = await db.scalar(
                select(Child).where(
                    Child.name == data.name, Child.birth_date == data.birth_date
                )
            )
            if child is None:
                child = await service.create_child(data)
                print(f"Created child {data.name}.")
            else:
                print(f"Skipped child {data.name}: already exists.")
            await service.link_user(child.id, admin.id)
            print(f"Linked {data.name} to {admin.email}.")


if __name__ == "__main__":
    asyncio.run(seed_children())
