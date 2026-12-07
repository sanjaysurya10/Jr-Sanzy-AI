"""integration_tokens, decisions, email_items and job_runs

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07

RLS is enabled on each with no policies, as on every table (PRD 5.2).
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _text(name: str, *, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.Text(), nullable=nullable)


def _time(name: str, *, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _jsonb(name: str) -> sa.Column[Any]:
    return sa.Column(name, postgresql.JSONB(), nullable=False)


def _create(name: str, *items: sa.schema.SchemaItem, user_owned: bool = True) -> None:
    columns: list[sa.schema.SchemaItem] = [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        *(
            sa.Column(
                column,
                sa.DateTime(timezone=True),
                server_default=sa.text("clock_timestamp()"),
                nullable=False,
            )
            for column in ("created_at", "updated_at")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{name}")),
    ]
    if user_owned:
        columns += [
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["users.id"],
                name=op.f(f"fk_{name}_user_id_users"),
                ondelete="CASCADE",
            ),
        ]
    op.create_table(name, *columns, *items)
    if user_owned:
        op.create_index(op.f(f"ix_{name}_user_id"), name, ["user_id"])
    op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")


def upgrade() -> None:
    _create(
        "integration_tokens",
        _text("provider"),
        _text("access_token_enc"),
        _text("refresh_token_enc"),
        _time("expires_at"),
        _text("scopes"),
        _text("status"),
        _time("last_sync_at", nullable=True),
        _time("reconnect_notified_at", nullable=True),
        _time("decisions_notified_at", nullable=True),
        sa.UniqueConstraint("user_id", "provider", name="uq_integration_tokens_user_id_provider"),
        sa.CheckConstraint(
            "status IN ('connected', 'needs_reconnect')",
            name=op.f("ck_integration_tokens_status_valid"),
        ),
    )
    _create(
        "decisions",
        _text("type"),
        _text("title"),
        _text("rationale"),
        _jsonb("payload"),
        _text("source"),
        _text("status"),
        _time("expires_at"),
        _time("decided_at", nullable=True),
        _text("reject_reason", nullable=True),
        sa.Column("result_ref", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired')",
            name=op.f("ck_decisions_status_valid"),
        ),
    )
    op.create_index(
        "ix_decisions_user_id_status_created_at", "decisions", ["user_id", "status", "created_at"]
    )
    _create(
        "email_items",
        _text("gmail_message_id"),
        _text("thread_id"),
        _text("sender"),
        _text("subject"),
        _time("received_at"),
        _text("snippet", nullable=True),
        _text("category"),
        sa.Column("relevance", sa.Integer(), nullable=False),
        _jsonb("reasons"),
        _text("triage_status"),
        _text("user_label", nullable=True),
        sa.Column("decision_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["decisions.id"],
            name=op.f("fk_email_items_decision_id_decisions"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "user_id", "gmail_message_id", name="uq_email_items_user_id_gmail_message_id"
        ),
        sa.CheckConstraint(
            "triage_status IN ('unscored', 'scored', 'failed')",
            name=op.f("ck_email_items_triage_status_valid"),
        ),
        sa.CheckConstraint(
            "user_label IN ('approved', 'rejected')",
            name=op.f("ck_email_items_user_label_valid"),
        ),
    )
    _create(
        "job_runs",
        _text("job_name"),
        _time("started_at"),
        _time("finished_at", nullable=True),
        _text("status"),
        _jsonb("counts"),
        _text("error", nullable=True),
        user_owned=False,
    )
    op.create_index(
        "ix_job_runs_job_name_started_at", "job_runs", ["job_name", sa.text("started_at DESC")]
    )


def downgrade() -> None:
    for name in ("job_runs", "email_items", "decisions", "integration_tokens"):
        op.drop_table(name)
