# AP-AEGIS frontend (Vite + React)

Basic UI for overview, change reviews, and scan history. Requires the FastAPI backend and PostGIS data (see repo root `README.md`).

## Setup

Install [Node.js](https://nodejs.org/) 18+ (includes `npm`), then:

```bash
cd frontend
npm install
cp .env.example .env   # optional — defaults to http://127.0.0.1:8000
npm run dev
```

Open http://127.0.0.1:5173 . Ensure the API is running (`uvicorn` on port 8000) and **`alembic upgrade head`** has been applied (includes migration `0003` so review PATCH works).

If the UI runs on another host/port, set `VITE_API_BASE` in `.env` and add that origin to the API’s `CORS_ORIGINS` environment variable (comma-separated).

## Build

```bash
npm run build
```

Static output is written to `dist/` (suitable for any static host in front of the API).
