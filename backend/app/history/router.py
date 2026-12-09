from fastapi import APIRouter, HTTPException
from .store import get, list_records

router = APIRouter(
    prefix="/api/history",
    tags=["Mission History"]
)

@router.get("")
def history_list():
    records = list_records()

    return [
        {
            "mission_id": r["mission_id"],
            "status": r.get("status"),
            "mission_type": (
                r.get("mission_type")
                or (r.get("plan") or {}).get("mission_type")
                or (r.get("telemetry") or {})
                    .get("configuration", {})
                    .get("mission_type")
            ),
            "deployment": r.get("deployment"),
            "archived": True
        }
        for r in records
    ]

@router.get("/{mission_id}")
def history_detail(mission_id: str):
    record = get(mission_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Archived mission not found"
        )

    return {
        **record,
        "archived": True
    }
