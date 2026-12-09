"""Serves the deployment planner page and its shared JS (explicit routes; no assumptions about existing mounts)."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

FRONT = Path(__file__).resolve().parents[3] / "frontend" / "geospatial"
SHARED = {"geo.js", "planner_logic.js"}
NOCACHE = {"Cache-Control": "no-cache"}
router = APIRouter()


@router.get("/deployment-planner", include_in_schema=False)
def planner_page():
    f = FRONT / "planner.html"
    if not f.is_file():
        raise HTTPException(404, "planner.html missing")
    return FileResponse(f, media_type="text/html", headers=NOCACHE)


@router.get("/shared/{name}", include_in_schema=False)
def shared_js(name: str):
    if name not in SHARED or not (FRONT / "shared" / name).is_file():
        raise HTTPException(404, "not found")
    return FileResponse(FRONT / "shared" / name, media_type="application/javascript", headers=NOCACHE)
