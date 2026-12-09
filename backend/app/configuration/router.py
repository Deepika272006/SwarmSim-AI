import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[3]

load_dotenv(ROOT / ".env", override=False)

router = APIRouter(
    prefix="/api/config",
    tags=["Configuration"]
)

@router.get("/cesium")
def cesium_configuration():
    token = os.getenv("CESIUM_ION_TOKEN", "").strip()

    return JSONResponse(
        {
            "configured": bool(token),
            "access_token": token
        },
        headers={"Cache-Control": "no-store"}
    )
