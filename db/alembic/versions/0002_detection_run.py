"""Add detection_run for vector/raster job tracking.

Revision ID: 0002_detection_run
Revises: 0001_initial
Create Date: 2026-05-20

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_detection_run"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "detection_run",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("model_version", sa.String(length=128), nullable=True),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_detection_run_status",
        ),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_detection_run_district_id", "detection_run", ["district_id"])
    op.create_index("ix_detection_run_created_at", "detection_run", ["created_at"])

    op.add_column("change_log", sa.Column("detection_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_change_log_detection_run",
        "change_log",
        "detection_run",
        ["detection_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_change_log_detection_run_id", "change_log", ["detection_run_id"])


def downgrade() -> None:
    op.drop_index("ix_change_log_detection_run_id", table_name="change_log")
    op.drop_constraint("fk_change_log_detection_run", "change_log", type_="foreignkey")
    op.drop_column("change_log", "detection_run_id")
    op.drop_index("ix_detection_run_created_at", table_name="detection_run")
    op.drop_index("ix_detection_run_district_id", table_name="detection_run")
    op.drop_table("detection_run")
