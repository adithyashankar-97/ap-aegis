import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas import (
    ChangeEventListItem,
    ChangeEventListResponse,
    ChangeEventReviewPatch,
    ChangeReviewVisuals,
    GeoJSONFeatureCollection,
)

router = APIRouter(prefix="/change-events", tags=["change-events"])

_ALLOWED_REVIEW_STATUS = frozenset(
    {"auto_approved", "human_approved", "human_rejected", "pending_review"}
)


def _as_geojson_dict(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


@router.get("", response_model=GeoJSONFeatureCollection)
def list_change_events(
    district_id: UUID | None = None,
    detection_run_id: UUID | None = None,
    limit: int = Query(default=500, le=2000),
    db: Session = Depends(get_db),
) -> GeoJSONFeatureCollection:
    where = []
    params: dict[str, Any] = {"limit": limit}
    if district_id is not None:
        where.append("district_id = :district_id")
        params["district_id"] = district_id
    if detection_run_id is not None:
        where.append("detection_run_id = :detection_run_id")
        params["detection_run_id"] = detection_run_id
    wh = ("WHERE " + " AND ".join(where)) if where else ""

    sql = text(
        f"""
        SELECT
          log_id::text,
          change_type::text,
          confidence_score,
          change_detection_status::text,
          property_id::text,
          ST_AsGeoJSON(COALESCE(geom_after, geom_before))::json AS geom_json
        FROM change_log
        {wh}
        ORDER BY record_update_date DESC
        LIMIT :limit
        """
    )
    features: list[dict[str, Any]] = []
    for row in db.execute(sql, params).mappings():
        gj = row["geom_json"]
        if gj is None:
            continue
        features.append(
            {
                "type": "Feature",
                "id": row["log_id"],
                "geometry": gj,
                "properties": {
                    "log_id": row["log_id"],
                    "change_type": row["change_type"],
                    "confidence_score": row["confidence_score"],
                    "change_detection_status": row["change_detection_status"],
                    "property_id": row["property_id"],
                },
            }
        )
    return GeoJSONFeatureCollection(features=features)


@router.get("/list", response_model=ChangeEventListResponse)
def list_change_events_table(
    district_id: UUID | None = None,
    detection_run_id: UUID | None = None,
    change_detection_status: str | None = None,
    image_source: str | None = None,
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    max_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
) -> ChangeEventListResponse:
    where: list[str] = []
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if district_id is not None:
        where.append("cl.district_id = :district_id")
        params["district_id"] = district_id
    if detection_run_id is not None:
        where.append("cl.detection_run_id = :detection_run_id")
        params["detection_run_id"] = detection_run_id
    if change_detection_status is not None:
        where.append("cl.change_detection_status::text = :cds")
        params["cds"] = change_detection_status
    if image_source is not None:
        where.append("cl.image_source = :image_source")
        params["image_source"] = image_source
    if min_confidence is not None:
        where.append("cl.confidence_score >= :min_confidence")
        params["min_confidence"] = min_confidence
    if max_confidence is not None:
        where.append("cl.confidence_score <= :max_confidence")
        params["max_confidence"] = max_confidence
    wh = ("WHERE " + " AND ".join(where)) if where else ""

    count_sql = text(f"SELECT COUNT(*)::int AS n FROM change_log cl {wh}")
    total = int(db.execute(count_sql, params).scalar_one())

    list_sql = text(
        f"""
        SELECT
          cl.log_id,
          cl.district_id,
          d.district_code,
          d.district_name,
          cl.property_id,
          cl.detection_run_id,
          cl.change_type::text AS change_type,
          cl.confidence_score,
          cl.change_detection_status::text AS change_detection_status,
          cl.image_source,
          cl.model_version,
          cl.record_update_date,
          cl.change_note,
          cl.constraint_violations
        FROM change_log cl
        JOIN district d ON d.id = cl.district_id
        {wh}
        ORDER BY cl.record_update_date DESC
        LIMIT :limit OFFSET :offset
        """
    )
    items: list[ChangeEventListItem] = []
    for row in db.execute(list_sql, params).mappings():
        r = dict(row)
        viol = r.get("constraint_violations")
        if isinstance(viol, list):
            viol_list: list[dict[str, Any]] | None = viol
        elif isinstance(viol, dict):
            viol_list = [viol]
        else:
            viol_list = None
        items.append(
            ChangeEventListItem(
                log_id=UUID(str(r["log_id"])),
                district_id=UUID(str(r["district_id"])),
                district_code=str(r["district_code"]),
                district_name=str(r["district_name"]),
                property_id=UUID(str(r["property_id"])) if r.get("property_id") else None,
                detection_run_id=UUID(str(r["detection_run_id"])) if r.get("detection_run_id") else None,
                change_type=str(r["change_type"]),
                confidence_score=float(r["confidence_score"]) if r.get("confidence_score") is not None else None,
                change_detection_status=str(r["change_detection_status"]),
                image_source=r.get("image_source"),
                model_version=r.get("model_version"),
                record_update_date=r["record_update_date"],
                change_note=r.get("change_note"),
                constraint_violations=viol_list,
            )
        )
    return ChangeEventListResponse(items=items, total=total)


@router.get("/{log_id}/review-visuals", response_model=ChangeReviewVisuals)
def get_change_review_visuals(log_id: UUID, db: Session = Depends(get_db)) -> ChangeReviewVisuals:
    """Return `geom_before` / `geom_after` as GeoJSON geometries plus a padded map bbox."""
    row = db.execute(
        text(
            """
            SELECT
              ST_AsGeoJSON(geom_before)::json AS gj_before,
              ST_AsGeoJSON(geom_after)::json AS gj_after
            FROM change_log
            WHERE log_id = :log_id
            """
        ),
        {"log_id": log_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Change log not found")
    bj = _as_geojson_dict(row.get("gj_before"))
    aj = _as_geojson_dict(row.get("gj_after"))
    if bj is None and aj is None:
        return ChangeReviewVisuals(log_id=log_id, before_geometry=None, after_geometry=None, bbox=None)

    bbox_row = db.execute(
        text(
            """
            SELECT
              ST_XMin(ext)::float AS min_lon,
              ST_YMin(ext)::float AS min_lat,
              ST_XMax(ext)::float AS max_lon,
              ST_YMax(ext)::float AS max_lat
            FROM (
              SELECT ST_Expand(
                ST_Envelope(ST_Union(geom_before, geom_after)),
                :pad_deg
              ) AS ext
              FROM change_log
              WHERE log_id = :log_id
            ) t
            """
        ),
        {"log_id": log_id, "pad_deg": 0.00028},
    ).mappings().first()
    if bbox_row is None or bbox_row.get("min_lon") is None:
        return ChangeReviewVisuals(
            log_id=log_id,
            before_geometry=bj,
            after_geometry=aj,
            bbox=None,
        )
    bbox = [
        float(bbox_row["min_lon"]),
        float(bbox_row["min_lat"]),
        float(bbox_row["max_lon"]),
        float(bbox_row["max_lat"]),
    ]
    return ChangeReviewVisuals(
        log_id=log_id,
        before_geometry=bj,
        after_geometry=aj,
        bbox=bbox,
    )


@router.patch("/{log_id}", response_model=ChangeEventListItem)
def patch_change_review(
    log_id: UUID,
    body: ChangeEventReviewPatch,
    db: Session = Depends(get_db),
) -> ChangeEventListItem:
    if body.change_detection_status not in _ALLOWED_REVIEW_STATUS:
        raise HTTPException(
            status_code=400,
            detail=f"change_detection_status must be one of: {sorted(_ALLOWED_REVIEW_STATUS)}",
        )
    try:
        res = db.execute(
            text(
                """
                UPDATE change_log
                SET
                  change_detection_status = CAST(:cds AS change_detection_status),
                  change_note = COALESCE(:note, change_note),
                  operator_id = COALESCE(CAST(:op AS uuid), operator_id),
                  record_update_date = now()
                WHERE log_id = :log_id
                """
            ),
            {
                "cds": body.change_detection_status,
                "note": body.change_note,
                "op": str(body.operator_id) if body.operator_id else None,
                "log_id": log_id,
            },
        )
        if res.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=404, detail="Change log not found")
        db.commit()
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise
    row = db.execute(
        text(
            """
            SELECT
              cl.log_id,
              cl.district_id,
              d.district_code,
              d.district_name,
              cl.property_id,
              cl.detection_run_id,
              cl.change_type::text AS change_type,
              cl.confidence_score,
              cl.change_detection_status::text AS change_detection_status,
              cl.image_source,
              cl.model_version,
              cl.record_update_date,
              cl.change_note,
              cl.constraint_violations
            FROM change_log cl
            JOIN district d ON d.id = cl.district_id
            WHERE cl.log_id = :log_id
            """
        ),
        {"log_id": log_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Change log not found")
    r = dict(row)
    viol = r.get("constraint_violations")
    if isinstance(viol, list):
        viol_list = viol
    elif isinstance(viol, dict):
        viol_list = [viol]
    else:
        viol_list = None
    return ChangeEventListItem(
        log_id=UUID(str(r["log_id"])),
        district_id=UUID(str(r["district_id"])),
        district_code=str(r["district_code"]),
        district_name=str(r["district_name"]),
        property_id=UUID(str(r["property_id"])) if r.get("property_id") else None,
        detection_run_id=UUID(str(r["detection_run_id"])) if r.get("detection_run_id") else None,
        change_type=str(r["change_type"]),
        confidence_score=float(r["confidence_score"]) if r.get("confidence_score") is not None else None,
        change_detection_status=str(r["change_detection_status"]),
        image_source=r.get("image_source"),
        model_version=r.get("model_version"),
        record_update_date=r["record_update_date"],
        change_note=r.get("change_note"),
        constraint_violations=viol_list,
    )
