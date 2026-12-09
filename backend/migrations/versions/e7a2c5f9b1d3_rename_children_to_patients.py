"""rename children to patients

Revision ID: e7a2c5f9b1d3
Revises: d5e8b1c4a7f2
Create Date: 2026-12-09 10:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7a2c5f9b1d3"
down_revision: str | Sequence[str] | None = "d5e8b1c4a7f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, old constraint, new constraint) after the tables are renamed.
CONSTRAINTS = [
    ("patients", "children_pkey", "patients_pkey"),
    ("patient_users", "child_users_pkey", "patient_users_pkey"),
    ("patient_users", "child_users_child_id_fkey", "patient_users_patient_id_fkey"),
    ("patient_users", "child_users_user_id_fkey", "patient_users_user_id_fkey"),
    ("patient_conditions", "child_conditions_pkey", "patient_conditions_pkey"),
    (
        "patient_conditions",
        "child_conditions_child_id_fkey",
        "patient_conditions_patient_id_fkey",
    ),
    (
        "patient_conditions",
        "child_conditions_condition_id_fkey",
        "patient_conditions_condition_id_fkey",
    ),
    (
        "patient_conditions",
        "child_conditions_created_by_user_id_fkey",
        "patient_conditions_created_by_user_id_fkey",
    ),
]
INDEXES = [
    ("ix_child_users_user_id", "ix_patient_users_user_id"),
    ("ix_child_conditions_condition_id", "ix_patient_conditions_condition_id"),
    (
        "ix_child_conditions_created_by_user_id",
        "ix_patient_conditions_created_by_user_id",
    ),
]
TABLES = [
    ("children", "patients"),
    ("child_users", "patient_users"),
    ("child_conditions", "patient_conditions"),
]
# Capability state and response type persisted in messages by the chat pipeline.
STATE_KEYS = ("registered_children", "registered_patients")
RESPONSE_TYPES = ("child_context", "patient_context")


def _rename_inside(forward: bool) -> None:
    """Renames inside the patient tables, which keep their new names throughout."""

    def pick(old: str, new: str) -> tuple[str, str]:
        return (old, new) if forward else (new, old)

    for table in ("patient_users", "patient_conditions"):
        old, new = pick("child_id", "patient_id")
        op.alter_column(table, old, new_column_name=new)
    for table, *pair in CONSTRAINTS:
        old, new = pick(*pair)
        op.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{old}" TO "{new}"')
    for pair in INDEXES:
        old, new = pick(*pair)
        op.execute(f'ALTER INDEX "{old}" RENAME TO "{new}"')

    old_key, new_key = pick(*STATE_KEYS)
    op.execute(
        f"UPDATE messages SET pipeline_state = ((pipeline_state::jsonb - '{old_key}') "
        f"|| jsonb_build_object('{new_key}', pipeline_state::jsonb -> '{old_key}'))::json "
        f"WHERE pipeline_state::jsonb -> '{old_key}' IS NOT NULL"
    )
    old_type, new_type = pick(*RESPONSE_TYPES)
    op.execute(
        f"UPDATE messages SET response_type = '{new_type}' "
        f"WHERE response_type = '{old_type}'"
    )


def upgrade() -> None:
    """Upgrade schema."""
    for old, new in TABLES:
        op.rename_table(old, new)
    _rename_inside(forward=True)


def downgrade() -> None:
    """Downgrade schema."""
    _rename_inside(forward=False)
    for old, new in TABLES:
        op.rename_table(new, old)
