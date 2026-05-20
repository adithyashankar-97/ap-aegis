from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas import DetectRequest, DetectResponse, DetectionRunOut
from app.services.vector_detect import run_vector_detection

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("/history", response_model=list[DetectionRunOut])
def list_runs(
    district_id: UUID | None = None,
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
) -> list[DetectionRunOut]:
    where = ""
    params: dict[str, object] = {"limit": limit}
    if district_id is not None:
        where = "WHERE district_id = :district_id"
        params["district_id"] = district_id
    rows = db.execute(
        text(
            f"""
            SELECT id, district_id, status, model_version, stats, error_message, created_at, completed_at
            FROM detection_run
            {where}
            ORDER BY created_at DESC
            LIMIT :limit
            """
        ),
        params,
    ).mappings()
    return [DetectionRunOut.model_validate(dict(r)) for r in rows]


@router.post("/detect", response_model=DetectResponse)
def start_detect(body: DetectRequest, db: Session = Depends(get_db)) -> DetectResponse:
    exists = db.execute(
        text("SELECT 1 FROM district WHERE id = :id"),
        {"id": body.district_id},
    ).first()
    if exists is None:
        raise HTTPException(status_code=404, detail="District not found")
    try:
        run_id, stats = run_vector_detection(db, body.district_id, body.model_version)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return DetectResponse(run_id=run_id, status="completed", stats=stats)


@router.get("/{run_id}", response_model=DetectionRunOut)
def get_run(run_id: UUID, db: Session = Depends(get_db)) -> DetectionRunOut:
    row = db.execute(
        text(
            """
            SELECT id, district_id, status, model_version, stats, error_message, created_at, completed_at
            FROM detection_run
            WHERE id = :id
            """
        ),
        {"id": run_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return DetectionRunOut.model_validate(dict(row))
