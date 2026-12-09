import json
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.commander.commander_api import app

ROOT = Path(__file__).resolve().parents[3]
FRONTEND = ROOT / "frontend"

app.mount(
    "/geospatial",
    StaticFiles(directory=FRONTEND / "geospatial"),
    name="geospatial"
)

@app.get("/command-center", include_in_schema=False)
def command_center():
    return FileResponse(
        FRONTEND / "geospatial" / "index.html"
    )

@app.get("/api/geospatial/telemetry")
def geospatial_telemetry():
    path = FRONTEND / "live" / "telemetry.json"

    if not path.exists():
        raise HTTPException(
            503, "Telemetry file unavailable"
        )

    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        raise HTTPException(
            503, "Telemetry snapshot unavailable"
        )

@app.get("/hybrid-dashboard", include_in_schema=False)
def hybrid_dashboard():
    return FileResponse(
        FRONTEND / "hybrid_dashboard.html"
    )

@app.get("/live/telemetry.json", include_in_schema=False)
def legacy_telemetry():
    return geospatial_telemetry()


@app.get("/home", include_in_schema=False)
def cinematic_home():
    return FileResponse(
        FRONTEND / "geospatial" / "home.html"
    )


# --- SwarmSim deployment router (batch1) ---
from backend.app.deployment.router import router as _deployment_router
app.include_router(_deployment_router)


# --- SwarmSim planner pages (batch2) ---
from backend.app.deployment.pages import router as _planner_pages
app.include_router(_planner_pages)


# SWARMSIM_HISTORY_INTEGRATION

import asyncio as _history_asyncio

from backend.app.history.router import (
    router as _history_router
)

from backend.app.history.archiver import (
    archive_loop as _history_archive_loop
)

app.include_router(_history_router)

@app.on_event("startup")
async def _start_history_archive():
    app.state.history_archive_task = (
        _history_asyncio.create_task(
            _history_archive_loop()
        )
    )

@app.on_event("shutdown")
async def _stop_history_archive():
    task = getattr(
        app.state,
        "history_archive_task",
        None
    )

    if task is not None:
        task.cancel()

        try:
            await task
        except _history_asyncio.CancelledError:
            pass


# SWARMSIM PERMANENT MEDIA API
from backend.app.media.router import router as _media_router
app.include_router(_media_router)


# SWARMSIM CESIUM CONFIGURATION
from backend.app.configuration.router import router as _config_router
app.include_router(_config_router)


# SWARMSIM CLOUD SECURITY
from backend.app.commander.cloud_security import (
    CloudSecurityMiddleware
)

app.add_middleware(CloudSecurityMiddleware)
