"""wake_events and briefings

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-07

RLS is enabled on both with no policies, as on every table (PRD 5.2).
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _column(name: str, kind: Any) -> sa.Column[Any]:
    return sa.Column(name, kind, nullable=False)


def _create(name: str, *items: sa.schema.SchemaItem) -> None:
    now = sa.text("clock_timestamp()")
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        _column("user_id", sa.Uuid()),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{name}")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{name}_user_id_users"), ondelete="CASCADE"
        ),
        *items,
    )
    op.create_index(op.f(f"ix_{name}_user_id"), name, ["user_id"])
    op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")


def upgrade() -> None:
    _create(
        "wake_events",
        _column("signal_type", sa.Text()),
        _column("occurred_at", sa.DateTime(timezone=True)),
        _column("local_date", sa.Date()),
        _column("status", sa.Text()),
        _column("reason", sa.Text()),
        sa.Column("greeting_spoken", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "status IN ('sleep', 'tentative', 'confirmed', 'ignored')",
            name=op.f("ck_wake_events_status_valid"),
        ),
    )
    op.create_index("ix_wake_events_user_id_local_date", "wake_events", ["user_id", "local_date"])
    _create(
        "briefings",
        _column("local_date", sa.Date()),
        _column("headline", sa.Text()),
        _column("bullets", postgresql.JSONB()),
        _column("full_text", sa.Text()),
        _column("source", sa.Text()),
        _column("trigger", sa.Text()),
        _column("version", sa.Integer()),
        _column("is_current", sa.Boolean()),
        sa.CheckConstraint("source IN ('ai', 'fallback')", name=op.f("ck_briefings_source_valid")),
        sa.CheckConstraint(
            "trigger IN ('wake', 'fallback_job', 'manual')",
            name=op.f("ck_briefings_trigger_valid"),
        ),
    )
    op.create_index(
        "uq_briefings_user_id_local_date_current",
        "briefings",
        ["user_id", "local_date"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )


def downgrade() -> None:
    op.drop_table("briefings")
    op.drop_table("wake_events")
