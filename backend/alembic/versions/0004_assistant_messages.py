"""assistant_messages and idempotency_keys

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-07

RLS is enabled on both tables with no policies, as on every table (PRD 5.2).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id_column() -> sa.Column[sa.Uuid]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _timestamp_columns() -> list[sa.Column[sa.DateTime]]:
    return [
        sa.Column(
            name,
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        )
        for name in ("created_at", "updated_at")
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
        "assistant_messages",
        _id_column(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("intent", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reply_text", sa.Text(), nullable=True),
        sa.Column("reply_detail", sa.Text(), nullable=True),
        sa.Column("action_type", sa.Text(), nullable=True),
        sa.Column("action_id", sa.Uuid(), nullable=True),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assistant_messages")),
        sa.UniqueConstraint("action_id", name=op.f("uq_assistant_messages_action_id")),
        _user_foreign_key("assistant_messages"),
        sa.CheckConstraint(
            "channel IN ('siri', 'pwa_mic', 'text')",
            name=op.f("ck_assistant_messages_channel_valid"),
        ),
    )
    op.create_index(op.f("ix_assistant_messages_user_id"), "assistant_messages", ["user_id"])
    op.create_index(
        "ix_assistant_messages_user_id_created_at",
        "assistant_messages",
        ["user_id", sa.text("created_at DESC")],
    )

    op.create_table(
        "idempotency_keys",
        _id_column(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_keys")),
        sa.UniqueConstraint(
            "user_id", "key", "endpoint", name="uq_idempotency_keys_user_id_key_endpoint"
        ),
        _user_foreign_key("idempotency_keys"),
    )
    op.create_index(op.f("ix_idempotency_keys_user_id"), "idempotency_keys", ["user_id"])

    for table_name in ("assistant_messages", "idempotency_keys"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_table("assistant_messages")
