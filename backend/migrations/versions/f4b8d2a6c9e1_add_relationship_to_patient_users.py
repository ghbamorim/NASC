"""add relationship to patient_users

Revision ID: f4b8d2a6c9e1
Revises: e7a2c5f9b1d3
Create Date: 2026-12-09 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4b8d2a6c9e1"
down_revision: str | Sequence[str] | None = "e7a2c5f9b1d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SELF_ONLY = sa.text("relationship = 'self'")


def upgrade() -> None:
    """Upgrade schema."""
    # Existing links are all caregivers of their children.
    op.add_column(
        "patient_users",
        sa.Column(
            "relationship", sa.String(length=20), nullable=False, server_default="child"
        ),
    )
    op.alter_column("patient_users", "relationship", server_default=None)
    op.create_index(
        "uq_patient_users_self_user",
        "patient_users",
        ["user_id"],
        unique=True,
        postgresql_where=SELF_ONLY,
    )
    op.create_index(
        "uq_patient_users_self_patient",
        "patient_users",
        ["patient_id"],
        unique=True,
        postgresql_where=SELF_ONLY,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_patient_users_self_patient", table_name="patient_users")
    op.drop_index("uq_patient_users_self_user", table_name="patient_users")
    op.drop_column("patient_users", "relationship")
