import asyncio
import json
import logging
import os

from urllib.request import urlopen
from urllib.parse import quote

from .store import save, get, TERMINAL

logger = logging.getLogger("swarmsim.history")

BASE = os.environ.get(
    "SWARMSIM_INTERNAL_API",
    "http://127.0.0.1:8000"
).rstrip("/")

def fetch(path):
    with urlopen(BASE + path, timeout=10) as response:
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
