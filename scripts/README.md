# Scripts

| Script | Purpose |
|--------|---------|
| [`download_geofabrik_ap.py`](download_geofabrik_ap.py) | Download Geofabrik **Andhra Pradesh** `*-latest-free.shp.zip` into `data/raw/geofabrik/`. |
| [`fetch_sentinel_scenes.py`](fetch_sentinel_scenes.py) | For each district in `config/districts.yaml` (or `districts.example.yaml`), POST to a **STAC** catalogue and save `data/raw/sentinel/<district_code>/stac_pair.json`. |
| [`seed_demo.py`](seed_demo.py) | Truncate + load districts; **synthetic** grid *or* **Geofabrik OSM** buildings + GIS layers + T1/T2 deltas (`--reset`, optional `--geofabrik-zip`). |
| [`geofabrik_io.py`](geofabrik_io.py) | Helpers to discover `*.shp` inside the Geofabrik zip and clip layers to a bbox. |
| [`stac_manifest.py`](stac_manifest.py) | Parse `data/raw/sentinel/<district>/stac_pair.json` for `imagery_catalogue` seeding. |

## Setup

From repository root, use the project **`.venv`**:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_geofabrik_ap.py
.venv/bin/python scripts/fetch_sentinel_scenes.py
```

`fetch_sentinel_scenes.py` needs network access to the STAC API. Override catalogue with `STAC_CATALOG_URL` or `--stac-url`.

Copy `config/districts.example.yaml` → `config/districts.yaml` and edit bboxes before repeated runs.

## Seed PostGIS

```bash
export DATABASE_URL=postgresql+psycopg://aegis:aegis@127.0.0.1:5432/aegis
cd db && ../.venv/bin/python -m alembic upgrade head && cd ..

# Synthetic-only (no OSM zip)
.venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml

# Real OSM from Geofabrik AP (download zip first with download_geofabrik_ap.py)
.venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml \
  --geofabrik-zip data/raw/geofabrik/southern-zone-latest-free.shp.zip --max-buildings 1500
```

If you ran `fetch_sentinel_scenes.py`, `seed_demo` reads `data/raw/sentinel/<district_code>/stac_pair.json` and uses real STAC item ids / footprints when inserting `imagery_catalogue`; otherwise it uses placeholders.
