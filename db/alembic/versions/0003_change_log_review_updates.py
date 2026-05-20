"""Allow updating review fields on change_log; keep rows non-deletable.

Revision ID: 0003_change_log_review
Revises: 0002_detection_run
Create Date: 2026-05-20

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_change_log_review"
down_revision: Union[str, None] = "0002_detection_run"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS change_log_immutable ON change_log;"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS forbid_change_log_mutation;"))

    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION change_log_guard()
            RETURNS trigger AS $$
            BEGIN
              IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'change_log rows cannot be deleted (log_id=%)', OLD.log_id;
              END IF;
              IF TG_OP = 'UPDATE' THEN
                IF OLD.log_id IS DISTINCT FROM NEW.log_id
                   OR OLD.district_id IS DISTINCT FROM NEW.district_id
                   OR OLD.property_id IS DISTINCT FROM NEW.property_id
                   OR OLD.change_type IS DISTINCT FROM NEW.change_type
                   OR OLD.image_capture_date IS DISTINCT FROM NEW.image_capture_date
                   OR OLD.image_source IS DISTINCT FROM NEW.image_source
                   OR OLD.geom_before IS DISTINCT FROM NEW.geom_before
                   OR OLD.geom_after IS DISTINCT FROM NEW.geom_after
                   OR OLD.gis_layer_reference IS DISTINCT FROM NEW.gis_layer_reference
                   OR OLD.constraint_violations IS DISTINCT FROM NEW.constraint_violations
                   OR OLD.model_version IS DISTINCT FROM NEW.model_version
                   OR OLD.confidence_score IS DISTINCT FROM NEW.confidence_score
                   OR OLD.detection_run_id IS DISTINCT FROM NEW.detection_run_id
                THEN
                  RAISE EXCEPTION
                    'change_log: only change_detection_status, operator_id, change_note, record_update_date may change (log_id=%)',
                    OLD.log_id;
                END IF;
                RETURN NEW;
              END IF;
              RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER change_log_guard
            BEFORE UPDATE OR DELETE ON change_log
            FOR EACH ROW EXECUTE FUNCTION change_log_guard();
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS change_log_guard ON change_log;"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS change_log_guard;"))

    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION forbid_change_log_mutation()
            RETURNS trigger AS $$
            BEGIN
              IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'change_log rows are immutable (log_id=%)', OLD.log_id;
              ELSIF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'change_log rows cannot be deleted (log_id=%)', OLD.log_id;
              END IF;
              RETURN NULL;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER change_log_immutable
            BEFORE UPDATE OR DELETE ON change_log
            FOR EACH ROW EXECUTE FUNCTION forbid_change_log_mutation();
            """
        )
    )
