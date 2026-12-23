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
    public_demo = (
        os.getenv("SWARMSIM_PUBLIC_DEMO", "0") == "1"
        and os.getenv("RENDER", "").lower() != "true"
    )

    token_name = (
        "SWARMSIM_PUBLIC_CESIUM_TOKEN"
        if public_demo else "CESIUM_ION_TOKEN"
    )

    token = os.getenv(token_name, "").strip()

    return JSONResponse(
        {
            "configured": bool(token),
            "access_token": token
        },
        headers={"Cache-Control": "no-store"}
    )
