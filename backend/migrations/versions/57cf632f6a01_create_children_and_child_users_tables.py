"""create children and child_users tables

Revision ID: 57cf632f6a01
Revises: 11cfd83c97dd
Create Date: 2026-12-01 08:19:21.155308

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "57cf632f6a01"
down_revision: str | Sequence[str] | None = "11cfd83c97dd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "children",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("nickname", sa.String(length=100), nullable=True),
        sa.Column("sex", sa.Enum("MALE", "FEMALE", name="sex"), nullable=True),
        sa.Column(
            "race_color",
            sa.Enum(
                "WHITE", "BLACK", "BROWN", "YELLOW", "INDIGENOUS", name="racecolor"
            ),
            nullable=True,
        ),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "child_users",
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("child_id", "user_id"),
    )
    op.create_index(
        op.f("ix_child_users_user_id"), "child_users", ["user_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_child_users_user_id"), table_name="child_users")
    op.drop_table("child_users")
    op.drop_table("children")

    sa.Enum(name="racecolor").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="sex").drop(op.get_bind(), checkfirst=True)
