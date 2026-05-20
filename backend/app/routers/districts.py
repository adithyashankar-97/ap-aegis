from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas import DistrictOut

router = APIRouter(prefix="/districts", tags=["districts"])


@router.get("/", response_model=list[DistrictOut])
def list_districts(db: Session = Depends(get_db)) -> list[DistrictOut]:
    rows = db.execute(
        text(
            """
            SELECT id, state_code, district_code, district_name
            FROM district
            ORDER BY district_name
            """
        )
    ).mappings()
    return [DistrictOut.model_validate(dict(r)) for r in rows]


@router.get("/{district_id}", response_model=DistrictOut)
def get_district(district_id: UUID, db: Session = Depends(get_db)) -> DistrictOut:
    row = db.execute(
        text(
            """
            SELECT id, state_code, district_code, district_name
            FROM district
            WHERE id = :id
            """
        ),
        {"id": district_id},
    ).mappings().first()
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="District not found")
    return DistrictOut.model_validate(dict(row))
