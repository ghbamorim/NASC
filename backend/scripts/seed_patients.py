"""Seed a sample patient linked to the oldest administrator.

The patient is matched by name and birth date, so running the seed again neither
duplicates it nor changes an existing record; a missing link is created.
"""

import asyncio
from datetime import date

from sqlalchemy import select

from app.core.dependencies.database import SessionLocal
from app.models.patient import Patient, Sex
from app.models.patient_user import PatientRelationship
from app.models.user import User
from app.repositories.patient_user import PatientUserRepository
from app.schemas.patient import PatientCreate
from app.services.patient import PatientService

PATIENTS = [
    PatientCreate(
        name="George Benício Barros de Souza",
        birth_date=date(2020, 3, 18),
        nickname="Benício",
        sex=Sex.MALE,
        race_color=None,
        relationship=PatientRelationship.CHILD,
    ),
]


async def seed_patients() -> None:
    async with SessionLocal() as db, db.begin():
        admin = await db.scalar(
            select(User).where(User.is_admin).order_by(User.created_at).limit(1)
        )
        if admin is None:
            print("No administrator found; run scripts/bootstrap_admin.py first.")
            return

        service = PatientService(db)
        for data in PATIENTS:
            patient = await db.scalar(
                select(Patient).where(
                    Patient.name == data.name, Patient.birth_date == data.birth_date
                )
            )
            if patient is None:
                await service.create_patient(data, admin)
                print(f"Created patient {data.name}.")
            else:
                print(f"Skipped patient {data.name}: already exists.")
                if (
                    await PatientUserRepository(db).get(patient.id, admin.id)
                    is not None
                ):
                    continue
                await service.link_user(patient.id, admin.id, data.relationship)
            print(f"Linked {data.name} to {admin.email}.")


if __name__ == "__main__":
    asyncio.run(seed_patients())
