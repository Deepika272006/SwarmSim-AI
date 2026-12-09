from fastapi import APIRouter
from fastapi.responses import JSONResponse

from . import service
from .models import DeploymentRequest, LocationCheck, MissionRef
from .service import DeploymentError

router = APIRouter(prefix="/api/deployments", tags=["deployments"])


def _run(fn, *a, ok=200):
    try:
        return JSONResponse(fn(*a), status_code=ok)
    except DeploymentError as e:
        return JSONResponse({"error": e.code, "detail": e.detail}, status_code=e.status)


@router.get("/config")
def get_config():
    return service.config()


@router.post("/validate-location")
def validate_location(body: LocationCheck):
    return service.validate_location(body.latitude, body.longitude, body.mode)


@router.post("")
def create_deployment(body: DeploymentRequest):
    return _run(service.create, body, ok=201)


@router.get("")
def list_deployments(limit: int = 100):
    return {"deployments": service.get_store().list(max(1, min(limit, 500)))}


@router.get("/by-mission/{mission_id}")
def deployment_for_mission(mission_id: str):
    return service.for_mission(mission_id)


@router.get("/{dep_id}")
def read_deployment(dep_id: str):
    return _run(service.get, dep_id)


@router.put("/{dep_id}")
def update_deployment(dep_id: str, body: DeploymentRequest):
    return _run(service.update, dep_id, body)


@router.post("/{dep_id}/bind")
def bind_deployment(dep_id: str, body: MissionRef):
    return JSONResponse(
        {
            "error": "INTERNAL_OPERATION_ONLY",
            "detail": "Use mission planning and approval APIs"
        },
        status_code=403
    )


@router.post("/{dep_id}/lock")
def lock_deployment(dep_id: str, body: MissionRef):
    return JSONResponse(
        {
            "error": "INTERNAL_OPERATION_ONLY",
            "detail": "Use mission planning and approval APIs"
        },
        status_code=403
    )
