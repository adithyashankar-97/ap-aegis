# Backend (FastAPI)

Use the repo **virtualenv** (`.venv`) so Python and dependencies are consistent.

Run from repository root with `PYTHONPATH=backend` so the `app` package resolves.

```bash
# One-time (repo root)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

export DATABASE_URL=postgresql+psycopg://aegis:aegis@127.0.0.1:5432/aegis
cd db && ../.venv/bin/python -m alembic upgrade head && cd ..
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Swagger: http://127.0.0.1:8000/docs  
- `GET /districts/` — list seeded districts  
- `GET /overview/latest-scans` — latest **completed** run per district + `change_log` aggregates for that run  
- `GET /runs/history` — recent detection runs (optional `district_id`, `limit`)  
- `POST /runs/detect` — body `{"district_id":"<uuid>","model_version":"vector-symdiff-v1"}`  
- `GET /change-events?district_id=<uuid>` — GeoJSON features  
- `GET /change-events/list` — tabular list with filters (`district_id`, `change_detection_status`, `image_source`, `min_confidence`, `max_confidence`, pagination)  
- `PATCH /change-events/{log_id}` — update `change_detection_status` (+ optional `change_note`); requires Alembic **`0003_change_log_review`** applied  

**CORS:** set `CORS_ORIGINS` (comma-separated) if the frontend is not on localhost port 5173.

Load demo data first (pick one):

```bash
export DATABASE_URL=postgresql+psycopg://aegis:aegis@127.0.0.1:5432/aegis
# Synthetic grid only
.venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml

# Real OSM buildings + GIS from Geofabrik AP zip (after download_geofabrik_ap.py)
.venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml \
  --geofabrik-zip data/raw/geofabrik/southern-zone-latest-free.shp.zip
```
