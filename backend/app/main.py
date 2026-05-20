import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import change_events, districts, health, overview, runs

app = FastAPI(title="ULB AP-AEGIS API", version="0.1.0")

_cors = os.getenv("CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
_origins = [o.strip() for o in _cors.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(districts.router)
app.include_router(overview.router)
app.include_router(runs.router)
app.include_router(change_events.router)
