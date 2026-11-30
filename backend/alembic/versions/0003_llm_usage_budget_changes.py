"""llm_usage and budget_changes

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30

RLS is enabled on both tables with no policies, as on every table (PRD 5.2).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id_column() -> sa.Column[sa.Uuid]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _timestamp_columns() -> list[sa.Column[sa.DateTime]]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
    ]


def _user_foreign_key(table_name: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["user_id"],
        ["users.id"],
        name=op.f(f"fk_{table_name}_user_id_users"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "llm_usage",
        _id_column(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("task", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_eur", sa.Numeric(12, 6), nullable=False),
        sa.Column("actual_cost_eur", sa.Numeric(12, 6), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("sensitive", sa.Boolean(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_usage")),
        _user_foreign_key("llm_usage"),
        sa.CheckConstraint(
            "status IN ('ok', 'error', 'blocked')", name=op.f("ck_llm_usage_status_valid")
        ),
    )
    op.create_index(op.f("ix_llm_usage_user_id"), "llm_usage", ["user_id"])
    op.create_index(
        "ix_llm_usage_user_id_created_at",
        "llm_usage",
        ["user_id", sa.text("created_at DESC")],
    )

    op.create_table(
        "budget_changes",
        _id_column(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("old_daily", sa.Numeric(10, 4), nullable=False),
        sa.Column("new_daily", sa.Numeric(10, 4), nullable=False),
        sa.Column("old_monthly", sa.Numeric(10, 4), nullable=False),
        sa.Column("new_monthly", sa.Numeric(10, 4), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_changes")),
        _user_foreign_key("budget_changes"),
    )
    op.create_index(op.f("ix_budget_changes_user_id"), "budget_changes", ["user_id"])

    for table_name in ("llm_usage", "budget_changes"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("budget_changes")
    op.drop_table("llm_usage")
