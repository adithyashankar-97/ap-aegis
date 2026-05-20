# ULB — AP-AEGIS MVP (database & data tooling)

Monorepo for Andhra Pradesh **AI-enabled geospatial intelligence** MVP. This iteration includes:

- **PostGIS** schema (district-scoped) via **Alembic**
- **Docker Compose** for local PostgreSQL/PostGIS
- **Scripts** to download Geofabrik AP shapefiles and query **Sentinel-2** STAC metadata per district bbox
- **FastAPI** backend and **Vite + React** frontend for overview, reviews, and scan history

## Revisit this version (first cut)

When you want to return to **exactly this tree** later:

```bash
git rev-parse HEAD   # copy the SHA; tag optionally: git tag -a mvp-first-cut <sha> -m "MVP first cut"
```

**Stack this README assumes:** PostGIS **16** / PostGIS **3.4** (`postgis/postgis:16-3.4`), Python **3.11+**, **Node.js 18+** (for Vite). Compose service publishes Postgres on **localhost:5432**; DB name/user/password default to **`aegis` / `aegis` / `aegis`** (see [`docker-compose.yml`](docker-compose.yml)).

---

## Prerequisites

- **Docker** — Docker Desktop (macOS/Windows) or Docker Engine + Compose v2 on Linux; the `docker` CLI must be on your `PATH`.
- **Python 3.11+**
- **Node.js 18+** and **npm** — for the `frontend/` Vite app

## Repository layout

| Path | Description |
|------|-------------|
| [`docker-compose.yml`](docker-compose.yml) | `postgis/postgis:16-3.4` on port `5432`. |
| [`db/`](db/) | Alembic project + SQL migrations. |
| [`config/districts.example.yaml`](config/districts.example.yaml) | Example district codes, names, and **WGS84 bboxes** for STAC + future clipping. |
| [`data/README.md`](data/README.md) | Where raw downloads live (`data/raw/`, gitignored except `.gitkeep`). |
| [`scripts/`](scripts/) | Download / STAC / PostGIS seed scripts. |
| [`backend/`](backend/) | FastAPI app (`app.main:app`). |
| [`frontend/`](frontend/) | Vite + React UI (overview, reviews, scan history). |
| [`requirements.txt`](requirements.txt) | Python dependencies for migrations, scripts, and API. |

## Quick start — get everything running

Do these **in order** from the repository root.

1. **PostGIS** — `docker compose up -d` (see [step 1](#1-start-postgis-docker)).
2. **Python env** — `python3 -m venv .venv` and `.venv/bin/pip install -r requirements.txt` ([step 2](#2-python-virtual-environment-required)).
3. **Env file** — `cp .env.example .env` and keep `DATABASE_URL` aligned with Compose ([step 3](#3-repository-root-env-file)).
4. **Schema** — export `DATABASE_URL` or `source .env` into the shell, then Alembic `upgrade head` ([step 4](#4-run-migrations)).
5. **Seed data** — `scripts/seed_demo.py` ([step 5](#5-seed-the-database)).
6. **Backend** — **uvicorn** with `PYTHONPATH=backend` ([step 6](#6-start-the-backend-api)).
7. **Frontend** — `npm install` / `npm run dev` in `frontend/` ([step 7](#7-start-the-frontend)).

Optional **before seeding** if you want real downloads: [Download data](#download-data-optional) (Geofabrik zip, Sentinel STAC JSON).

---

## Data pipeline (high level)

End-to-end flow from config to UI:

1. **District config** — Copy [`config/districts.example.yaml`](config/districts.example.yaml) to `config/districts.yaml` (or pass the example path to scripts). Bboxes drive STAC search areas and Geofabrik clipping.
2. **(Optional) OSM extract** — `scripts/download_geofabrik_ap.py` fetches the Geofabrik **India southern zone** shapefile zip (includes Andhra Pradesh) into `data/raw/geofabrik/`.
3. **(Optional) Sentinel metadata** — `scripts/fetch_sentinel_scenes.py` queries a STAC API (default: Earth Search) per district bbox and writes `data/raw/sentinel/<district_code>/stac_pair.json` (and related JSON). Without this step, seeding still works using **placeholder** imagery rows.
4. **PostGIS seed** — `scripts/seed_demo.py` loads districts, ULB clips, properties, GIS overlays, imagery catalogue rows (from STAC files when present), and demo change-detection artefacts (`detection_run`, `change_log`, etc.). Use `--reset` to wipe and reload seed data for a clean demo.
5. **API + UI** — FastAPI reads the same database; the React app calls the API (default `http://127.0.0.1:8000`).

More detail on folders and sources: [`data/README.md`](data/README.md).

---

## 1. Start PostGIS (Docker)

### Docker Desktop / Engine

Start the Docker daemon, then from the repo root:

```bash
docker compose up -d
docker compose ps          # db should become healthy after a few seconds
```

### Colima (macOS)

The Docker CLI talks to whatever socket **`DOCKER_HOST`** points to. Colima’s daemon is **not** on `/var/run/docker.sock` by default, so either:

```bash
export DOCKER_HOST="unix://${HOME}/.colima/default/docker.sock"
docker compose up -d
```

…or add that `export` to `~/.zshrc` / `~/.bashrc` so every terminal (and IDE tasks) see it. Check with `colima status` — it prints the exact `docker socket:` path.

Compose project name: **`ulb-aegis`** (see top-level `name` in [`docker-compose.yml`](docker-compose.yml)).

Default DB: `aegis` / user `aegis` / password `aegis` (change for real deployments). Port **5432** is published to localhost — avoid clashes with another local Postgres.

If Compose prints a **platform** warning (`linux/amd64` vs `linux/arm64`), the image may still run under emulation on Apple Silicon; for native ARM images, check [PostGIS Docker Hub tags](https://hub.docker.com/r/postgis/postgis/tags) and optionally set `platform:` in [`docker-compose.yml`](docker-compose.yml) once you confirm a suitable arm64 tag.

## 2. Python virtual environment (required)

Create **`.venv`** once at the repo root and install dependencies into it. Use **`.venv/bin/python`** (and **`.venv/bin/pip`**) for all commands so you never depend on a random system Python.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Optional: `source .venv/bin/activate` so `python` / `pip` refer to the venv for that shell session.

## 3. Repository root env file

```bash
cp .env.example .env
```

`DATABASE_URL` must use the **`postgresql+psycopg://`** scheme (psycopg v3), for example:

`postgresql+psycopg://aegis:aegis@localhost:5432/aegis`

The **backend** loads this repo-root `.env` via Pydantic settings (`backend/app/config.py`) when you start uvicorn from the repo root. Optional: `STAC_CATALOG_URL` for scripts (see `.env.example`).

## 4. Run migrations

Alembic reads **`DATABASE_URL` from the environment** (it does not load `.env` on its own). From the repo root, either export it explicitly or load `.env` into your shell, then run migrations:

```bash
set -a && source .env && set +a   # zsh/bash: export vars from .env for this shell
cd db && ../.venv/bin/python -m alembic upgrade head && cd ..
```

Alternatively, a one-liner without sourcing:

```bash
DATABASE_URL=postgresql+psycopg://aegis:aegis@localhost:5432/aegis \
  cd db && ../.venv/bin/python -m alembic upgrade head && cd ..
```

See [`db/README.md`](db/README.md) for more on the migration layout.

## 5. Seed the database

Seeding requires **`DATABASE_URL`** set (or present in `.env`) and migrations at **head**. Always run from the **repository root**.

**Synthetic demo only** (no Geofabrik zip; fastest first run):

```bash
export DATABASE_URL=postgresql+psycopg://aegis:aegis@127.0.0.1:5432/aegis
.venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml
```

**Real OSM buildings + GIS layers** (after `download_geofabrik_ap.py`; large zip):

```bash
export DATABASE_URL=postgresql+psycopg://aegis:aegis@127.0.0.1:5432/aegis
.venv/bin/python scripts/seed_demo.py --reset --config config/districts.example.yaml \
  --geofabrik-zip data/raw/geofabrik/southern-zone-latest-free.shp.zip
```

If `data/raw/sentinel/<district_code>/stac_pair.json` exists (from `fetch_sentinel_scenes.py`), seeding uses it for **`imagery_catalogue`**; otherwise placeholders are used.

## 6. Start the backend API

From the **repository root**, with PostGIS up and migrations + seed done:

```bash
export DATABASE_URL=postgresql+psycopg://aegis:aegis@127.0.0.1:5432/aegis   # optional if already in .env
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- **OpenAPI / Swagger:** http://127.0.0.1:8000/docs  
- **CORS:** defaults allow `http://127.0.0.1:5173` and `http://localhost:5173`. If the UI runs elsewhere, set **`CORS_ORIGINS`** (comma-separated list) in the environment before starting uvicorn.

Further endpoint notes: [`backend/README.md`](backend/README.md).

## 7. Start the frontend

From the **repository root**:

```bash
cd frontend
cp .env.example .env    # optional; default API is http://127.0.0.1:8000
npm install
npm run dev
```

Vite defaults to **http://localhost:5173** (or the URL printed in the terminal). `VITE_API_BASE` in [`frontend/.env.example`](frontend/.env.example) must match where uvicorn listens (no trailing slash).

Screens: **Overview** (latest completed run per district), **Reviews** (filters + status updates), **Scan history** (`GET /runs/history`).

## Download data (optional)

Use these when you want **real** OSM extracts and/or Sentinel STAC manifests before seeding.

```bash
# Geofabrik Andhra Pradesh (southern zone zip — large, hundreds of MB)
.venv/bin/python scripts/download_geofabrik_ap.py

# Sentinel-2 STAC JSON per district (requires network)
cp config/districts.example.yaml config/districts.yaml
.venv/bin/python scripts/fetch_sentinel_scenes.py --config config/districts.yaml
```

Outputs:

- `data/raw/geofabrik/southern-zone-latest-free.shp.zip` — Geofabrik **southern zone** shapefiles (includes Andhra Pradesh; per-state AP `*-latest-free.shp.zip` is not published).
- `data/raw/sentinel/<district_code>/stac_pair.json` (+ `stac_page.json`)

## Schema (summary)

| Table | Role |
|-------|------|
| `district` | State/district identity + optional multipolygon boundary |
| `ulb_boundary` | Study clip inside a district |
| `imagery_catalogue` | Scene metadata (`product_id`, `uri`, footprint, cloud %) |
| `property_record` | Property geometries (`district_id` denormalized) |
| `gis_layer_feature` | Constraint / overlay features |
| `property_snapshot` | Optional **T1/T2** geometry snapshots |
| `change_log` | Change events; core geometry/facts stay fixed; **review fields** (`change_detection_status`, `operator_id`, `change_note`) may be updated (migration `0003_change_log_review`). |

Details: [`db/README.md`](db/README.md).
