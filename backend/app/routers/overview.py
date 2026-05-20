"""Aggregated view of the latest completed detection run per district."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas import DistrictLatestScanSummary, OverviewResponse

router = APIRouter(prefix="/overview", tags=["overview"])

_CHANGE_TYPES = (
    "new_construction",
    "expansion",
    "demolition",
    "encroachment",
    "land_use_change",
    "boundary_correction",
    "manual_edit",
)
_STATUSES = ("pending_review", "human_approved", "human_rejected", "auto_approved")


@router.get("/latest-scans", response_model=OverviewResponse)
def latest_scans_per_district(db: Session = Depends(get_db)) -> OverviewResponse:
    sql = text(
        """
        WITH latest_run AS (
            SELECT DISTINCT ON (district_id)
                id,
                district_id,
                model_version,
                created_at,
                completed_at
            FROM detection_run
            WHERE status = 'completed'
            ORDER BY district_id, COALESCE(completed_at, created_at) DESC
        )
        SELECT
            d.id AS district_id,
            d.district_code,
            d.district_name,
            lr.id AS run_id,
            lr.model_version,
            lr.created_at AS run_created_at,
            lr.completed_at AS run_completed_at,
            COUNT(cl.log_id)::int AS changes_total,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'new_construction')::int AS ct_new_construction,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'expansion')::int AS ct_expansion,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'demolition')::int AS ct_demolition,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'encroachment')::int AS ct_encroachment,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'land_use_change')::int AS ct_land_use_change,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'boundary_correction')::int AS ct_boundary_correction,
            COUNT(cl.log_id) FILTER (WHERE cl.change_type::text = 'manual_edit')::int AS ct_manual_edit,
            COUNT(cl.log_id) FILTER (WHERE cl.change_detection_status::text = 'pending_review')::int AS st_pending_review,
            COUNT(cl.log_id) FILTER (WHERE cl.change_detection_status::text = 'human_approved')::int AS st_human_approved,
            COUNT(cl.log_id) FILTER (WHERE cl.change_detection_status::text = 'human_rejected')::int AS st_human_rejected,
            COUNT(cl.log_id) FILTER (WHERE cl.change_detection_status::text = 'auto_approved')::int AS st_auto_approved
        FROM district d
        LEFT JOIN latest_run lr ON lr.district_id = d.id
        LEFT JOIN change_log cl ON cl.detection_run_id = lr.id
        GROUP BY d.id, d.district_code, d.district_name, lr.id, lr.model_version, lr.created_at, lr.completed_at
        ORDER BY d.district_name
        """
    )
    districts: list[DistrictLatestScanSummary] = []
    for row in db.execute(sql).mappings():
        r = dict(row)
        by_type: dict[str, int] = {}
        for ct in _CHANGE_TYPES:
            key = f"ct_{ct}"
            if r.get(key):
                by_type[ct] = int(r[key])
        by_status: dict[str, int] = {}
        for st in _STATUSES:
            key = f"st_{st}"
            if r.get(key):
                by_status[st] = int(r[key])
        run_id = r.get("run_id")
        districts.append(
            DistrictLatestScanSummary(
                district_id=UUID(str(r["district_id"])),
                district_code=str(r["district_code"]),
                district_name=str(r["district_name"]),
                run_id=UUID(str(run_id)) if run_id is not None else None,
                model_version=r.get("model_version"),
                run_created_at=r.get("run_created_at"),
                run_completed_at=r.get("run_completed_at"),
                changes_total=int(r["changes_total"] or 0),
                by_change_type=by_type,
                by_status=by_status,
            )
        )
    return OverviewResponse(districts=districts)
