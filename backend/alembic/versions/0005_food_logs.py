"""food_logs

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07

RLS is enabled with no policies, as on every table (PRD 5.2).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "food_logs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("eaten_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("items", postgresql.JSONB(), nullable=False),
        sa.Column("calories_kcal", sa.Float(), nullable=False),
        sa.Column("protein_g", sa.Float(), nullable=False),
        sa.Column("carbs_g", sa.Float(), nullable=False),
        sa.Column("fat_g", sa.Float(), nullable=False),
        sa.Column("image_sha256", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_food_logs")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_food_logs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "source IN ('photo', 'manual', 'voice')", name=op.f("ck_food_logs_source_valid")
        ),
    )
    op.create_index(op.f("ix_food_logs_user_id"), "food_logs", ["user_id"])
    op.create_index(
        "ix_food_logs_user_id_eaten_at", "food_logs", ["user_id", sa.text("eaten_at DESC")]
    )
    op.create_index(
        "ix_food_logs_user_id_image_sha256_created_at",
        "food_logs",
        ["user_id", "image_sha256", "created_at"],
    )
    op.execute("ALTER TABLE food_logs ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("food_logs")
