import os
import math
import sqlite3
import uuid
from datetime import datetime, timezone

from . import geo
from .models import DeploymentRequest
from .region import in_supported_region, region_source
from .store import Store
from .cloud_store import CloudStore
from backend.app.history.cloud_store import enabled as cloud_enabled

# Fixed geographic reference used by the existing hybrid (PX4) display
# (frontend/geospatial/index.html updateOrigin). Hybrid deployments cannot move.
HYBRID_REFERENCE = (47.3979709, 8.5461636)
MIN_AREA_M2, MAX_AREA_M2 = 100.0, 25_000_000.0
MIN_RADIUS_M = 10.0
MAX_SIDE_M = 5000.0
HYBRID_MAX_DISTANCE_M = 10_000.0
ENFORCEMENT_NOTE = "Visualization-only mission boundary"

_store = None


class DeploymentError(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


def get_store():
    global _store
    if _store is None:
        _store = CloudStore() if cloud_enabled() else Store()
    return _store


def set_store(store):
    global _store
    _store = store


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _check_point(lat, lon, mode, what):
    if mode == "HYBRID":
        d = geo.haversine_m(lat, lon, *HYBRID_REFERENCE)
        if d > HYBRID_MAX_DISTANCE_M:
            raise DeploymentError(422, "OUTSIDE_HYBRID_REFERENCE", f"{what} is {d:.0f} m from the fixed hybrid simulation reference")
        return "hybrid_reference"
    ok, source = in_supported_region(lat, lon)
    if not ok:
        raise DeploymentError(422, "OUTSIDE_SUPPORTED_REGION", f"{what} is outside the supported India region ({source})")
    return source


def validate_location(lat, lon, mode="LIGHTWEIGHT"):
    try:
        source = _check_point(lat, lon, mode, "Location")
        return {"valid": True, "reason": None, "region_source": source}
    except DeploymentError as e:
        return {"valid": False, "reason": e.detail, "code": e.code, "region_source": region_source()}


def _boundary_metrics(b, origin, mode):
    """Returns dict with area, local polygon (east, north from origin) and centre."""
    olat, olon = origin
    if b.type == "circle":
        if not MIN_RADIUS_M <= b.radius_m <= math.sqrt(MAX_AREA_M2 / math.pi):
            raise DeploymentError(422, "INVALID_BOUNDARY", "circle radius out of range")
        area = math.pi * b.radius_m ** 2
        ce, cn = geo.geodetic_to_enu(olat, olon, b.center.latitude, b.center.longitude)
        inside = math.hypot(-ce, -cn) <= b.radius_m
        pts = [b.center]
    elif b.type == "rectangle":
        if not (MIN_RADIUS_M <= b.width_m <= MAX_SIDE_M and MIN_RADIUS_M <= b.height_m <= MAX_SIDE_M):
            raise DeploymentError(422, "INVALID_BOUNDARY", "rectangle sides must be 10 m to 5000 m")
        area = b.width_m * b.height_m
        ce, cn = geo.geodetic_to_enu(olat, olon, b.center.latitude, b.center.longitude)
        inside = abs(-ce) <= b.width_m / 2 and abs(-cn) <= b.height_m / 2
        hw, hh = b.width_m / 2, b.height_m / 2
        pts = [b.center]
        for de, dn in ((hw, hh), (hw, -hh), (-hw, -hh), (-hw, hh)):
            la, lo = geo.enu_to_geodetic(b.center.latitude, b.center.longitude, de, dn)
            pts.append(type(b.center)(latitude=la, longitude=lo))
    else:
        loc = [geo.geodetic_to_enu(olat, olon, v.latitude, v.longitude) for v in b.vertices]
        if not geo.polygon_is_simple(loc):
            raise DeploymentError(422, "INVALID_BOUNDARY", "polygon edges intersect each other")
        area = geo.polygon_area_m2(loc)
        inside = geo.point_in_polygon(0.0, 0.0, loc)
        pts = list(b.vertices)
    if not MIN_AREA_M2 <= area <= MAX_AREA_M2:
        raise DeploymentError(422, "INVALID_BOUNDARY", f"area {area:.0f} m2 outside {MIN_AREA_M2:.0f}..{MAX_AREA_M2:.0f} m2")
    if not inside:
        raise DeploymentError(422, "ORIGIN_OUTSIDE_BOUNDARY", "deployment origin must lie inside the mission boundary")
    for p in pts:
        _check_point(p.latitude, p.longitude, mode, "Boundary point")
    return {"area_m2": round(area, 2), "area_km2": round(area / 1e6, 6)}


def _resolve_origin(req):
    if req.mode == "HYBRID":
        if req.origin is None:
            return HYBRID_REFERENCE
        if geo.haversine_m(req.origin.latitude, req.origin.longitude, *HYBRID_REFERENCE) > 1.0:
            raise DeploymentError(409, "HYBRID_ORIGIN_FIXED",
                                  "Hybrid PX4 simulation keeps its original geographic origin and cannot be relocated")
        return HYBRID_REFERENCE
    if req.origin is None:
        raise DeploymentError(422, "ORIGIN_REQUIRED", "A deployment location must be chosen explicitly")
    return (req.origin.latitude, req.origin.longitude)


def _build(req: DeploymentRequest, dep_id, created_at):
    if os.getenv("SWARMSIM_PUBLIC_DEMO", "0") == "1":
        if req.mode != "LIGHTWEIGHT":
            raise DeploymentError(
                403, "PUBLIC_DEMO_MODE",
                "Public demo supports lightweight simulation only"
            )
        if req.fleet_size != 10:
            raise DeploymentError(
                422, "INVALID_FLEET_SIZE",
                "Public demo requires exactly 10 drones"
            )

    if not req.confirmed:
        raise DeploymentError(422, "CONFIRMATION_REQUIRED", "Deployment must be explicitly confirmed by the user")
    origin = _resolve_origin(req)
    source = _check_point(origin[0], origin[1], req.mode, "Deployment origin")
    metrics, enforcement, labels = None, "NONE", []
    if req.boundary is not None:
        metrics = _boundary_metrics(req.boundary, origin, req.mode)
        enforcement = "VISUALIZATION_ONLY"
        labels.append(ENFORCEMENT_NOTE)
    if source == "approximate_outline":
        labels.append("Region check uses an approximate outline, not an official boundary")
    if req.mode == "DEMO":
        labels.append("Illustrative demonstration - not a live mission")
    if req.mode == "HYBRID":
        labels.append("Hybrid mode keeps its original PX4 simulation origin")
    return {
        "id": dep_id, "created_at": created_at, "name": req.name.strip(),
        "origin": {"latitude": origin[0], "longitude": origin[1]},
        "mode": req.mode, "fleet_size": req.fleet_size,
        "boundary": req.boundary.model_dump() if req.boundary else None,
        "boundary_metrics": metrics, "boundary_enforcement": enforcement,
        "region_source": source,
        "client_reported": {"terrain_available": req.terrain_available, "weather_available": req.weather_available},
        "status": "CONFIRMED", "mission_id": None, "locked_at": None, "labels": labels,
    }


def create(req: DeploymentRequest):
    rec = _build(req, "dep_" + uuid.uuid4().hex[:12], _now())
    get_store().insert(rec)
    return rec


def get(dep_id):
    rec = get_store().get(dep_id)
    if rec is None:
        raise DeploymentError(404, "NOT_FOUND", "deployment not found")
    return rec


def for_mission(mission_id):
    rec = get_store().get_by_mission(mission_id)
    if rec is None:
        return {"deployment": None, "legacy": True,
                "label": "Legacy mission - deployment origin unknown (created before deployment metadata existed)"}
    return {"deployment": rec, "legacy": False}


def update(dep_id, req: DeploymentRequest):
    def fn(rec):
        if rec["status"] != "CONFIRMED":
            raise DeploymentError(409, "DEPLOYMENT_LOCKED",
                                  f"Deployment is {rec['status']}; create a new deployment to change location")
        new = _build(req, rec["id"], rec["created_at"])
        return new
    out = get_store().mutate(dep_id, fn)
    if out is None:
        raise DeploymentError(404, "NOT_FOUND", "deployment not found")
    return out


def bind(dep_id, mission_id):
    def fn(rec):
        if rec["mode"] == "DEMO":
            raise DeploymentError(409, "DEMO_NOT_LAUNCHABLE", "Illustrative demo deployments cannot be bound to a mission")
        if rec["status"] == "CONFIRMED":
            rec.update(status="BOUND", mission_id=mission_id)
            return rec
        if rec["mission_id"] == mission_id:
            return rec  # idempotent
        raise DeploymentError(409, "DEPLOYMENT_IN_USE", "Deployment already belongs to another mission")
    try:
        out = get_store().mutate(dep_id, fn)
    except sqlite3.IntegrityError:
        raise DeploymentError(409, "MISSION_ALREADY_HAS_DEPLOYMENT", "Mission already has a deployment")
    if out is None:
        raise DeploymentError(404, "NOT_FOUND", "deployment not found")
    return out


def lock(dep_id, mission_id):
    def fn(rec):
        if rec["status"] == "CONFIRMED" or rec["mission_id"] != mission_id:
            raise DeploymentError(409, "NOT_BOUND_TO_MISSION", "Deployment is not bound to this mission")
        if rec["status"] == "BOUND":
            rec.update(status="LOCKED", locked_at=_now())
        return rec
    out = get_store().mutate(dep_id, fn)
    if out is None:
        raise DeploymentError(404, "NOT_FOUND", "deployment not found")
    return out


def config():
    return {
        "region": {"name": "India", "source": region_source(),
                   "authoritative": region_source() != "approximate_outline"},
        "limits": {"min_area_m2": MIN_AREA_M2, "max_area_m2": MAX_AREA_M2, "max_fleet": 10},
        "hybrid_reference": {"latitude": HYBRID_REFERENCE[0], "longitude": HYBRID_REFERENCE[1]},
        "modes": ["LIGHTWEIGHT", "HYBRID", "DEMO"],
        "boundary_enforcement": "VISUALIZATION_ONLY",
        "boundary_note": ENFORCEMENT_NOTE,
        "default_selection": None,
    }
