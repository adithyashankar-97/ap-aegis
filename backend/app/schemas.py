from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class DistrictOut(BaseModel):
    id: UUID
    state_code: str
    district_code: str
    district_name: str


class DetectRequest(BaseModel):
    district_id: UUID
    model_version: str = Field(default="vector-symdiff-v1")


class DetectResponse(BaseModel):
    run_id: UUID
    status: str
    stats: dict[str, Any]


class DetectionRunOut(BaseModel):
    id: UUID
    district_id: UUID
    status: str
    model_version: str | None
    stats: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class GeoJSONFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[dict[str, Any]]


class ChangeEventListItem(BaseModel):
    log_id: UUID
    district_id: UUID
    district_code: str
    district_name: str
    property_id: UUID | None
    detection_run_id: UUID | None
    change_type: str
    confidence_score: float | None
    change_detection_status: str
    image_source: str | None
    model_version: str | None
    record_update_date: datetime
    change_note: str | None
    constraint_violations: list[dict[str, Any]] | None = None


class ChangeEventListResponse(BaseModel):
    items: list[ChangeEventListItem]
    total: int


class ChangeReviewVisuals(BaseModel):
    """Geo footprints from `change_log` for side-by-side map review (typically T1 vs T2 snapshots)."""

    log_id: UUID
    before_geometry: dict[str, Any] | None = None
    after_geometry: dict[str, Any] | None = None
    bbox: list[float] | None = None  # [west, south, east, north] in WGS84 degrees


class ChangeEventReviewPatch(BaseModel):
    change_detection_status: str
    change_note: str | None = None
    operator_id: UUID | None = None


class DistrictLatestScanSummary(BaseModel):
    district_id: UUID
    district_code: str
    district_name: str
    run_id: UUID | None = None
    model_version: str | None = None
    run_created_at: datetime | None = None
    run_completed_at: datetime | None = None
    changes_total: int = 0
    by_change_type: dict[str, int] = Field(default_factory=dict)
    by_status: dict[str, int] = Field(default_factory=dict)


class OverviewResponse(BaseModel):
    districts: list[DistrictLatestScanSummary]
