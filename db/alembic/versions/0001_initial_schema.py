"""Initial PostGIS schema: district, ULB clip, imagery, properties, GIS layers, snapshots, change_log.

Revision ID: 0001_initial
Revises:
Create Date: 2025-05-20

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS postgis;"))

    land_use_type = postgresql.ENUM(
        "built_residential",
        "built_commercial",
        "built_industrial",
        "open_plot",
        "water_body",
        "road",
        "vegetation",
        "unknown",
        name="land_use_type",
        create_type=False,
    )
    verification_status = postgresql.ENUM(
        "auto_verified",
        "human_verified",
        "needs_review",
        "disputed",
        name="verification_status",
        create_type=False,
    )
    gis_layer_type = postgresql.ENUM(
        "water_buffer",
        "road_row",
        "public_land",
        "master_plan_zone",
        "sensitive_area",
        "water_body",
        "road",
        "landuse",
        "natural",
        "other",
        name="gis_layer_type",
        create_type=False,
    )
    change_type = postgresql.ENUM(
        "new_construction",
        "expansion",
        "demolition",
        "encroachment",
        "land_use_change",
        "boundary_correction",
        "manual_edit",
        name="change_type",
        create_type=False,
    )
    change_detection_status = postgresql.ENUM(
        "auto_approved",
        "human_approved",
        "human_rejected",
        "pending_review",
        name="change_detection_status",
        create_type=False,
    )

    bind = op.get_bind()
    land_use_type.create(bind, checkfirst=True)
    verification_status.create(bind, checkfirst=True)
    gis_layer_type.create(bind, checkfirst=True)
    change_type.create(bind, checkfirst=True)
    change_detection_status.create(bind, checkfirst=True)

    op.create_table(
        "district",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("state_code", sa.String(length=8), nullable=False),
        sa.Column("district_code", sa.String(length=64), nullable=False),
        sa.Column("district_name", sa.String(length=255), nullable=False),
        sa.Column(
            "boundary_geom",
            Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("district_code", name="uq_district_district_code"),
    )

    op.create_table(
        "ulb_boundary",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "geom",
            Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ulb_boundary_district_id", "ulb_boundary", ["district_id"])

    op.create_table(
        "imagery_catalogue",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("acquisition_date", sa.Date(), nullable=True),
        sa.Column("sensor", sa.String(length=64), nullable=True),
        sa.Column("product_id", sa.String(length=512), nullable=True),
        sa.Column("granule_id", sa.String(length=512), nullable=True),
        sa.Column("resolution_m", sa.Float(), nullable=True),
        sa.Column("uri", sa.Text(), nullable=True),
        sa.Column(
            "footprint",
            Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True),
            nullable=True,
        ),
        sa.Column("cloud_cover_pct", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_imagery_catalogue_district_id", "imagery_catalogue", ["district_id"])
    op.create_index(
        "ix_imagery_catalogue_district_product",
        "imagery_catalogue",
        ["district_id", "product_id"],
    )

    op.create_table(
        "property_record",
        sa.Column("property_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("ulb_boundary_id", sa.Uuid(), nullable=True),
        sa.Column(
            "geom",
            Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
            nullable=False,
        ),
        sa.Column(
            "land_use_type",
            land_use_type,
            nullable=False,
            server_default=sa.text("'unknown'::land_use_type"),
        ),
        sa.Column("built_up_area_sqm", sa.Float(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column(
            "verification_status",
            verification_status,
            nullable=False,
            server_default=sa.text("'needs_review'::verification_status"),
        ),
        sa.Column("baseline_image_id", sa.Uuid(), nullable=True),
        sa.Column(
            "last_updated",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.ForeignKeyConstraint(["baseline_image_id"], ["imagery_catalogue.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ulb_boundary_id"], ["ulb_boundary.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("property_id"),
    )
    op.create_index("ix_property_record_district_id", "property_record", ["district_id"])
    op.create_index(
        "ix_property_record_district_verification",
        "property_record",
        ["district_id", "verification_status"],
    )

    op.create_table(
        "gis_layer_feature",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("layer_type", gis_layer_type, nullable=False),
        sa.Column("properties", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "geom",
            Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gis_layer_feature_district_id", "gis_layer_feature", ["district_id"])
    op.create_index(
        "ix_gis_layer_feature_district_layer_type",
        "gis_layer_feature",
        ["district_id", "layer_type"],
    )

    op.create_table(
        "property_snapshot",
        sa.Column("snapshot_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=16), nullable=False),
        sa.Column(
            "geom",
            Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=True),
            nullable=False,
        ),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("label IN ('T1', 'T2')", name="ck_property_snapshot_label"),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["property_id"], ["property_record.property_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("snapshot_id"),
    )
    op.create_index("ix_property_snapshot_district_id", "property_snapshot", ["district_id"])
    op.create_index(
        "ix_property_snapshot_property_label",
        "property_snapshot",
        ["property_id", "label"],
    )

    op.create_table(
        "change_log",
        sa.Column("log_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("district_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=True),
        sa.Column("change_type", change_type, nullable=False),
        sa.Column("image_capture_date", sa.Date(), nullable=True),
        sa.Column("image_source", sa.String(length=512), nullable=True),
        sa.Column(
            "change_detection_status",
            change_detection_status,
            nullable=False,
            server_default=sa.text("'pending_review'::change_detection_status"),
        ),
        sa.Column(
            "geom_before",
            Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=False),
            nullable=True,
        ),
        sa.Column(
            "geom_after",
            Geometry(geometry_type="GEOMETRY", srid=4326, spatial_index=False),
            nullable=True,
        ),
        sa.Column("gis_layer_reference", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("constraint_violations", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("model_version", sa.String(length=128), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("operator_id", sa.Uuid(), nullable=True),
        sa.Column(
            "record_update_date",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("change_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["district_id"], ["district.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["property_id"], ["property_record.property_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("log_id"),
    )
    op.create_index("ix_change_log_district_id", "change_log", ["district_id"])
    op.create_index("ix_change_log_property_record_update", "change_log", ["property_id", "record_update_date"])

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


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS change_log_immutable ON change_log;"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS forbid_change_log_mutation;"))

    op.drop_index("ix_change_log_property_record_update", table_name="change_log")
    op.drop_index("ix_change_log_district_id", table_name="change_log")
    op.drop_table("change_log")

    op.drop_index("ix_property_snapshot_property_label", table_name="property_snapshot")
    op.drop_index("ix_property_snapshot_district_id", table_name="property_snapshot")
    op.drop_table("property_snapshot")

    op.drop_index("ix_gis_layer_feature_district_layer_type", table_name="gis_layer_feature")
    op.drop_index("ix_gis_layer_feature_district_id", table_name="gis_layer_feature")
    op.drop_table("gis_layer_feature")

    op.drop_index("ix_property_record_district_verification", table_name="property_record")
    op.drop_index("ix_property_record_district_id", table_name="property_record")
    op.drop_table("property_record")

    op.drop_index("ix_imagery_catalogue_district_product", table_name="imagery_catalogue")
    op.drop_index("ix_imagery_catalogue_district_id", table_name="imagery_catalogue")
    op.drop_table("imagery_catalogue")

    op.drop_index("ix_ulb_boundary_district_id", table_name="ulb_boundary")
    op.drop_table("ulb_boundary")

    op.drop_table("district")

    op.execute(sa.text("DROP TYPE IF EXISTS change_detection_status"))
    op.execute(sa.text("DROP TYPE IF EXISTS change_type"))
    op.execute(sa.text("DROP TYPE IF EXISTS gis_layer_type"))
    op.execute(sa.text("DROP TYPE IF EXISTS verification_status"))
    op.execute(sa.text("DROP TYPE IF EXISTS land_use_type"))
