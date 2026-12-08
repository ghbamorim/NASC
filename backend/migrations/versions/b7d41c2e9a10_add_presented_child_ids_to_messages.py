"""add presented child ids to messages

Revision ID: b7d41c2e9a10
Revises: eb0c07a8d6e5
Create Date: 2026-12-07 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d41c2e9a10"
down_revision: str | Sequence[str] | None = "eb0c07a8d6e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "messages", sa.Column("presented_child_ids", sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("messages", "presented_child_ids")
