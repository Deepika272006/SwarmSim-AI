import asyncio
import json
import logging
import os
import base64

from urllib.request import Request, urlopen
from urllib.parse import quote

from .store import save, get, TERMINAL

logger = logging.getLogger("swarmsim.history")

PORT = os.environ.get("PORT", "8000")

BASE = os.environ.get(
    "SWARMSIM_INTERNAL_API",
    f"http://127.0.0.1:{PORT}"
).rstrip("/")

def fetch(path):
    headers = {}

    cloud = (
        os.getenv("SWARMSIM_CLOUD", "0") == "1"
        or os.getenv("RENDER", "").lower() == "true"
    )

    if cloud:
        username = os.environ["SWARMSIM_USERNAME"]
        password = os.environ["SWARMSIM_PASSWORD"]

        if BASE != f"http://127.0.0.1:{PORT}":
            raise RuntimeError("Unsafe internal API address")

        credentials = f"{username}:{password}"
        encoded = base64.b64encode(
            credentials.encode()
        ).decode()

        headers["Authorization"] = f"Basic {encoded}"

    request = Request(BASE + path, headers=headers)

    with urlopen(request, timeout=10) as response:
        return json.load(response)

def archive_once():
    records = fetch("/api/missions")

    if isinstance(records, dict):
        records = records.get("missions", [])

    count = 0

    for summary in records:
        mid = summary.get("mission_id")

        if not mid:
            continue

        if summary.get("status") not in TERMINAL:
            continue

        existing = get(mid)

        if existing and existing.get("status") in TERMINAL:
            continue

        record = fetch(
            "/api/missions/" + quote(mid, safe="")
        )

        if record.get("status") not in TERMINAL:
            continue

        record.setdefault("mission_id", mid)

        save(record)

        count += 1
        logger.info("Archived mission %s", mid)

    return count

async def archive_loop():
    await asyncio.sleep(3)

    while True:
        try:
            await asyncio.to_thread(archive_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Mission archive check failed")

        await asyncio.sleep(5)
