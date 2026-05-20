"""Vector change detection: compare T1 vs T2 property snapshots (Shapely + PostGIS inserts)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from shapely import from_wkt, to_wkt
from shapely.geometry.base import BaseGeometry
from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass
class ChangeRow:
    change_type: str
    property_id: UUID | None
    geom_before: BaseGeometry | None
    geom_after: BaseGeometry | None
    confidence_score: float
    change_detection_status: str
    constraint_violations: list[dict[str, Any]]
    gis_layer_reference: list[str]


def _geom_wkt(g: BaseGeometry | None) -> str | None:
    if g is None:
        return None
    g2 = g if g.is_valid else g.buffer(0)
    return to_wkt(g2, rounding_precision=8)


def _load_snapshots(session: Session, district_id: UUID) -> tuple[dict[UUID, BaseGeometry], dict[UUID, BaseGeometry]]:
    q = text(
        """
        SELECT property_id, label, ST_AsText(geom) AS wkt
        FROM property_snapshot
        WHERE district_id = :district_id
        """
    )
    t1: dict[UUID, BaseGeometry] = {}
    t2: dict[UUID, BaseGeometry] = {}
    for row in session.execute(q, {"district_id": district_id}).mappings():
        pid = UUID(str(row["property_id"]))
        geom = from_wkt(row["wkt"])
        if row["label"] == "T1":
            t1[pid] = geom
        elif row["label"] == "T2":
            t2[pid] = geom
    return t1, t2


def _gis_constraints_for_polygon(session: Session, district_id: UUID, geom: BaseGeometry) -> tuple[list[str], list[dict[str, Any]]]:
    wkt = _geom_wkt(geom)
    if not wkt:
        return [], []
    q = text(
        """
        SELECT id::text, layer_type::text
        FROM gis_layer_feature
        WHERE district_id = :district_id
          AND ST_Intersects(geom, ST_GeomFromText(:wkt, 4326))
        """
    )
    refs: list[str] = []
    violations: list[dict[str, Any]] = []
    for row in session.execute(q, {"district_id": district_id, "wkt": wkt}).mappings():
        refs.append(f"{row['layer_type']}:{row['id']}")
        violations.append({"layer_type": row["layer_type"], "feature_id": row["id"]})
    return refs, violations


def _classify_pair(g1: BaseGeometry, g2: BaseGeometry) -> tuple[str, float, str]:
    """Return (change_type, confidence 0-1, change_detection_status)."""
    a1 = max(g1.area, 1e-18)
    a2 = max(g2.area, 1e-18)
    sym = g1.symmetric_difference(g2)
    sym_area = sym.area
    rel = sym_area / max(a1, a2, 1e-18)
    if rel < 1e-6:
        return ("boundary_correction", 0.99, "auto_approved")  # effectively no-op; caller skips

    ratio = a2 / a1
    if ratio < 0.75:
        return ("demolition", 0.82, "pending_review")
    if ratio > 1.25 and g2.contains(g1):
        return ("expansion", 0.78, "pending_review")
    if ratio > 1.05:
        return ("expansion", 0.72, "pending_review")
    if ratio < 0.95:
        return ("demolition", 0.72, "pending_review")
    return ("boundary_correction", 0.65, "pending_review")


def build_changes(session: Session, district_id: UUID) -> list[ChangeRow]:
    t1, t2 = _load_snapshots(session, district_id)
    out: list[ChangeRow] = []

    for pid, g1 in t1.items():
        if pid not in t2:
            refs, viol = _gis_constraints_for_polygon(session, district_id, g1)
            out.append(
                ChangeRow(
                    change_type="demolition",
                    property_id=pid,
                    geom_before=g1,
                    geom_after=None,
                    confidence_score=0.7,
                    change_detection_status="pending_review",
                    constraint_violations=viol,
                    gis_layer_reference=refs,
                )
            )
            continue
        g2 = t2[pid]
        if g1.equals(g2):
            continue
        ctype, conf, status = _classify_pair(g1, g2)
        if ctype == "boundary_correction" and conf >= 0.99:
            continue
        merged = g1.union(g2)
        refs, viol = _gis_constraints_for_polygon(session, district_id, merged)
        out.append(
            ChangeRow(
                change_type=ctype,
                property_id=pid,
                geom_before=g1,
                geom_after=g2,
                confidence_score=conf,
                change_detection_status=status,
                constraint_violations=viol,
                gis_layer_reference=refs,
            )
        )

    for pid, g2 in t2.items():
        if pid not in t1:
            refs, viol = _gis_constraints_for_polygon(session, district_id, g2)
            out.append(
                ChangeRow(
                    change_type="new_construction",
                    property_id=pid,
                    geom_before=None,
                    geom_after=g2,
                    confidence_score=0.74,
                    change_detection_status="pending_review",
                    constraint_violations=viol,
                    gis_layer_reference=refs,
                )
            )

    return out


def persist_changes(
    session: Session,
    district_id: UUID,
    run_id: UUID,
    changes: list[ChangeRow],
    model_version: str,
) -> dict[str, Any]:
    insert_sql = text(
        """
        INSERT INTO change_log (
            district_id,
            property_id,
            change_type,
            geom_before,
            geom_after,
            constraint_violations,
            model_version,
            confidence_score,
            change_detection_status,
            detection_run_id,
            image_source,
            gis_layer_reference
        ) VALUES (
            :district_id,
            :property_id,
            CAST(:change_type AS change_type),
            CASE WHEN trim(COALESCE(:wb, '')) = '' THEN CAST(NULL AS geometry(Geometry,4326))
                 ELSE ST_SetSRID(ST_GeomFromText(:wb, 4326), 4326) END,
            CASE WHEN trim(COALESCE(:wa, '')) = '' THEN CAST(NULL AS geometry(Geometry,4326))
                 ELSE ST_SetSRID(ST_GeomFromText(:wa, 4326), 4326) END,
            CAST(:viol AS jsonb),
            :model_version,
            :confidence,
            CAST(:cds AS change_detection_status),
            :run_id,
            :image_source,
            :gis_refs
        )
        """
    )
    counts: dict[str, int] = {}
    for ch in changes:
        counts[ch.change_type] = counts.get(ch.change_type, 0) + 1
        session.execute(
            insert_sql,
            {
                "district_id": district_id,
                "property_id": ch.property_id,
                "change_type": ch.change_type,
                "wb": _geom_wkt(ch.geom_before) or "",
                "wa": _geom_wkt(ch.geom_after) or "",
                "viol": json.dumps(ch.constraint_violations),
                "model_version": model_version,
                "confidence": ch.confidence_score,
                "cds": ch.change_detection_status,
                "run_id": run_id,
                "image_source": "vector_snapshot_diff",
                "gis_refs": ch.gis_layer_reference,
            },
        )
    return {"changes_written": len(changes), "by_type": counts}


def run_vector_detection(session: Session, district_id: UUID, model_version: str) -> tuple[UUID, dict[str, Any]]:
    run_row = session.execute(
        text(
            """
            INSERT INTO detection_run (district_id, status, model_version)
            VALUES (:district_id, 'running', :mv)
            RETURNING id
            """
        ),
        {"district_id": district_id, "mv": model_version},
    ).one()
    run_id: UUID = run_row[0]
    changes = build_changes(session, district_id)
    stats = persist_changes(session, district_id, run_id, changes, model_version)
    session.execute(
        text(
            """
            UPDATE detection_run
            SET status = 'completed', stats = CAST(:stats AS jsonb), completed_at = now()
            WHERE id = :id
            """
        ),
        {"id": run_id, "stats": json.dumps(stats)},
    )
    return run_id, stats
