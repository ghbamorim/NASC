"""create child_conditions table

Revision ID: d5e8b1c4a7f2
Revises: c3a91f2d7e45
Create Date: 2026-12-09 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5e8b1c4a7f2"
down_revision: str | Sequence[str] | None = "c3a91f2d7e45"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "child_conditions",
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("condition_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["child_id"], ["children.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["condition_id"], ["clinical_conditions.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("child_id", "condition_id"),
    )
    op.create_index(
        op.f("ix_child_conditions_condition_id"),
        "child_conditions",
        ["condition_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_child_conditions_created_by_user_id"),
        "child_conditions",
        ["created_by_user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_child_conditions_created_by_user_id"), table_name="child_conditions"
    )
    op.drop_index(
        op.f("ix_child_conditions_condition_id"), table_name="child_conditions"
    )
    op.drop_table("child_conditions")
