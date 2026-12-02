"""create clinical history tables

Revision ID: 9b04f4a799c4
Revises: 57cf632f6a01
Create Date: 2026-12-01 10:24:02.169666

"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "9b04f4a799c4"
down_revision: str | Sequence[str] | None = "57cf632f6a01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "clinical_conditions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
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
        sa.UniqueConstraint("code"),
    )

    clinical_conditions = sa.table(
        "clinical_conditions",
        sa.column("id", sa.Uuid()),
        sa.column("code", sa.String(50)),
        sa.column("name", sa.String(255)),
    )

    op.bulk_insert(
        clinical_conditions,
        [
            {
                "id": uuid4(),
                "code": "ASD",
                "name": "Autism Spectrum Disorder",
            },
            {
                "id": uuid4(),
                "code": "ADHD",
                "name": "Attention-Deficit/Hyperactivity Disorder",
            },
            {
                "id": uuid4(),
                "code": "EPILEPSY",
                "name": "Epilepsy",
            },
            {
                "id": uuid4(),
                "code": "ID",
                "name": "Intellectual Disability",
            },
        ],
    )

    op.create_table(
        "child_diagnoses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("condition_id", sa.Uuid(), nullable=False),
        sa.Column(
            "support_level",
            sa.Enum("LEVEL_1", "LEVEL_2", "LEVEL_3", name="supportlevel"),
            nullable=True,
        ),
        sa.Column("diagnosed_at", sa.Date(), nullable=True),
        sa.Column("reported_by", sa.Uuid(), nullable=True),
        sa.Column(
            "source",
            sa.Enum(
                "CAREGIVER_REPORT",
                "PROFESSIONAL_ASSESSMENT",
                name="diagnosissource",
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "SUPERSEDED", "DISCARDED", name="diagnosisstatus"),
            nullable=False,
        ),
        sa.Column("supersedes_id", sa.Uuid(), nullable=True),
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
        sa.ForeignKeyConstraint(["reported_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["supersedes_id"],
            ["child_diagnoses.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("supersedes_id"),
    )

    op.create_index(
        op.f("ix_child_diagnoses_child_id"),
        "child_diagnoses",
        ["child_id"],
        unique=False,
    )

    op.create_index(
        "uq_child_diagnoses_active",
        "child_diagnoses",
        ["child_id", "condition_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "pending_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("child_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                "CREATE_DIAGNOSIS",
                "REVISE_DIAGNOSIS",
                "DISCARD_DIAGNOSIS",
                name="pendingactiontype",
            ),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "EXECUTED",
                "REJECTED",
                "EXPIRED",
                "CANCELLED",
                name="pendingactionstatus",
            ),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
            ["conversation_id"], ["conversations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "uq_pending_actions_user_conversation",
        "pending_actions",
        ["user_id", "conversation_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_pending_actions_user_conversation",
        table_name="pending_actions",
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.drop_table("pending_actions")

    op.drop_index(
        "uq_child_diagnoses_active",
        table_name="child_diagnoses",
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.drop_index(op.f("ix_child_diagnoses_child_id"), table_name="child_diagnoses")
    op.drop_table("child_diagnoses")
    op.drop_table("clinical_conditions")

    op.execute("DROP TYPE pendingactionstatus")
    op.execute("DROP TYPE pendingactiontype")
    op.execute("DROP TYPE diagnosisstatus")
    op.execute("DROP TYPE diagnosissource")
    op.execute("DROP TYPE supportlevel")
