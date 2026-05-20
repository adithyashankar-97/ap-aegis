# Database (PostGIS + Alembic)

## Prerequisites

- Docker (for PostGIS) or any reachable Postgres with **PostGIS**
- Python **3.11+** (repo targets 3.11+; use the project **`.venv`**)

## Quick start

From repository root:

```bash
docker compose up -d
cp .env.example .env
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd db && ../.venv/bin/python -m alembic upgrade head && cd ..
```

`DATABASE_URL` in `.env` must use the **`postgresql+psycopg://`** driver URL so Alembic matches `psycopg` v3.

## Migrations

- Config: [`alembic.ini`](alembic.ini)
- Environment: [`alembic/env.py`](alembic/env.py)
- Revisions: [`alembic/versions/`](alembic/versions/)

Create a new revision:

```bash
cd db
../.venv/bin/python -m alembic revision -m "describe_change"
```

## Schema overview

| Table | Role |
|-------|------|
| `district` | Andhra Pradesh district identity + optional boundary polygon |
| `ulb_boundary` | Study clip polygon inside a district |
| `imagery_catalogue` | Sentinel-2 (or other) scene metadata + local URI |
| `property_record` | Property polygons (denormalized `district_id`) |
| `gis_layer_feature` | Constraint / overlay features (water, zones, etc.) |
| `property_snapshot` | Optional T1/T2 geometry snapshots for vector change detection |
| `detection_run` | Vector/raster detection job metadata |
| `change_log` | Change events; **DELETE** blocked; **UPDATE** allowed only for review columns (`change_detection_status`, `operator_id`, `change_note`, `record_update_date`) after migration `0003_change_log_review` |

PostgreSQL ENUM types: `land_use_type`, `verification_status`, `gis_layer_type`, `change_type`, `change_detection_status`.
