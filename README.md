# ULB — AP-AEGIS MVP (database & data tooling)

Monorepo for Andhra Pradesh **AI-enabled geospatial intelligence** MVP. This iteration includes:

- **PostGIS** schema (district-scoped) via **Alembic**
- **Docker Compose** for local PostgreSQL/PostGIS
- **Scripts** to download Geofabrik AP shapefiles and query **Sentinel-2** STAC metadata per district bbox

## Prerequisites

- **Docker** — Docker Desktop (macOS/Windows) or Docker Engine + Compose v2 on Linux; the `docker` CLI must be on your `PATH`.
- Python **3.11+**

## Repository layout

| Path | Description |
|------|-------------|
| [`docker-compose.yml`](docker-compose.yml) | `postgis/postgis:16-3.4` on port `5432`. |
| [`db/`](db/) | Alembic project + SQL migrations. |
| [`config/districts.example.yaml`](config/districts.example.yaml) | Example district codes, names, and **WGS84 bboxes** for STAC + future clipping. |
| [`data/README.md`](data/README.md) | Where raw downloads live (`data/raw/`, gitignored except `.gitkeep`). |
| [`scripts/`](scripts/) | Download / STAC helper scripts. |
| [`frontend/`](frontend/) | Vite + React UI (overview, reviews, scan history). |
| [`requirements.txt`](requirements.txt) | Python dependencies for migrations + scripts. |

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

## 3. Run migrations

```bash
cp .env.example .env
# Ensure DATABASE_URL matches docker-compose credentials
cd db && ../.venv/bin/python -m alembic upgrade head && cd ..
```

`DATABASE_URL` must use the **`postgresql+psycopg://`** scheme (psycopg v3), for example:

`postgresql+psycopg://aegis:aegis@localhost:5432/aegis`

## 4. Download data

```bash
# Geofabrik Andhra Pradesh shapefiles (large zip — hundreds of MB)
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

## Web UI (basic)

```bash
cd frontend && npm install && npm run dev
```

Copy [`frontend/.env.example`](frontend/.env.example) to `frontend/.env` if you need a non-default API URL. Set **`CORS_ORIGINS`** on the API (comma-separated) if the UI runs on another origin; defaults include `http://127.0.0.1:5173` and `http://localhost:5173`.

Screens: **Overview** (latest completed run per district), **Reviews** (filters + status updates), **Scan history** (`GET /runs/history`).

## Backend API

See [`backend/README.md`](backend/README.md): seed demo data, run **uvicorn** with `PYTHONPATH=backend` and `.venv/bin/python`.
