import sqlite3
import uuid
import re
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from backend.app.media import cloud_media

router = APIRouter(
    prefix="/api/media",
    tags=["Media Storage"]
)

ROOT = Path(__file__).resolve().parents[3]
MEDIA = ROOT / "data" / "media"
FILES = MEDIA / "files"
DB = MEDIA / "media.db"

FILES.mkdir(parents=True, exist_ok=True)

MAX_FILE = 50 * 1024 * 1024
MAX_STORAGE = 1024 * 1024 * 1024

write_lock = Lock()

@contextmanager
def database():
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()

with database() as db:
    db.execute("""
        CREATE TABLE IF NOT EXISTS media (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            mission_id TEXT NOT NULL,
            drone_id TEXT NOT NULL,
            camera_type TEXT NOT NULL,
            created_at TEXT NOT NULL,
            duration REAL NOT NULL,
            size INTEGER NOT NULL
        )
    """)

def public_record(row):
    item = dict(row)
    item["url"] = "/api/media/" + item["id"] + "/file"
    item["download_url"] = item["url"] + "?download=true"
    return item

def get_record(media_id):
    if cloud_media.enabled():
        return cloud_media.get_record(media_id)

    with database() as db:
        row = db.execute(
            "SELECT * FROM media WHERE id=?",
            (media_id,)
        ).fetchone()

    if row is None:
        raise HTTPException(404, "Media not found")

    return dict(row)

@router.get("")
def list_media(
    mission_id: str = "",
    camera_type: str = ""
):
    if cloud_media.enabled():
        return [
            public_record(r)
            for r in cloud_media.list_records(
                mission_id, camera_type
            )
        ]

    sql = "SELECT * FROM media WHERE 1=1"
    params = []

    if mission_id:
        sql += " AND mission_id=?"
        params.append(mission_id)

    if camera_type:
        sql += " AND camera_type=?"
        params.append(camera_type)

    sql += " ORDER BY created_at DESC"

    with database() as db:
        rows = db.execute(sql, params).fetchall()

    return [public_record(r) for r in rows]

@router.get("/storage")
def storage_status():
    if cloud_media.enabled():
        records = cloud_media.list_records()
        return {
            "items": len(records),
            "used_bytes": sum(r["size"] for r in records),
            "limit_bytes": MAX_STORAGE,
            "maximum_file_bytes": MAX_FILE
        }

    with database() as db:
        row = db.execute("""
            SELECT COUNT(*) AS count,
                   COALESCE(SUM(size),0) AS used
            FROM media
        """).fetchone()

    return {
        "items": row["count"],
        "used_bytes": row["used"],
        "limit_bytes": MAX_STORAGE,
        "maximum_file_bytes": MAX_FILE
    }

@router.post("", status_code=201)
async def save_media(
    request: Request,
    mission_id: str = "UNKNOWN",
    drone_id: str = "UNKNOWN",
    camera_type: str = "geographical",
    duration: float = 0
):
    import math

    if camera_type not in {
        "geographical", "synthetic"
    }:
        raise HTTPException(400, "Invalid camera type")

    if not math.isfinite(duration) or not 0 <= duration <= 3600:
        raise HTTPException(400, "Invalid duration")

    for value in (mission_id, drone_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
            raise HTTPException(400, "Invalid metadata")

    mime = request.headers.get(
        "content-type", ""
    ).split(";")[0].strip().lower()

    extensions = {
        "image/png": ".png",
        "video/webm": ".webm"
    }

    if mime not in extensions:
        raise HTTPException(415, "Unsupported media type")

    media_id = uuid.uuid4().hex

    filename = media_id + extensions[mime]
    destination = FILES / filename
    temporary = FILES / (media_id + ".tmp")

    size = 0
    signature = b""

    try:
        with temporary.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)

                if size > MAX_FILE:
                    raise HTTPException(
                        413, "File exceeds 50 MB"
                    )

                if len(signature) < 8:
                    signature = (signature + chunk)[:8]

                out.write(chunk)

        if mime == "image/png":
            valid = signature.startswith(
                b"\x89PNG\r\n\x1a\n"
            )
        else:
            valid = signature.startswith(
                b"\x1a\x45\xdf\xa3"
            )

        if not valid:
            raise HTTPException(400, "Invalid media file")

        if cloud_media.enabled():
            record = {
                "id": media_id,
                "filename": filename,
                "media_type": mime,
                "mission_id": mission_id,
                "drone_id": drone_id,
                "camera_type": camera_type,
                "created_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "duration": duration,
                "size": size
            }

            def save_cloud():
                with write_lock:
                    records = cloud_media.list_records()
                    used = sum(r["size"] for r in records)

                    if used + size > MAX_STORAGE:
                        raise HTTPException(
                            507, "Media storage limit reached"
                        )

                    return cloud_media.save(
                        record, temporary
                    )

            saved = await run_in_threadpool(save_cloud)
            temporary.unlink(missing_ok=True)
            return public_record(saved)

        with write_lock:
            with database() as db:
                used = db.execute(
                    "SELECT COALESCE(SUM(size),0) FROM media"
                ).fetchone()[0]

                if used + size > MAX_STORAGE:
                    raise HTTPException(
                        507, "Media storage limit reached"
                    )

                temporary.replace(destination)

                db.execute("""
                    INSERT INTO media VALUES
                    (?,?,?,?,?,?,?,?,?)
                """, (
                    media_id,
                    filename,
                    mime,
                    mission_id,
                    drone_id,
                    camera_type,
                    datetime.now(timezone.utc).isoformat(),
                    duration,
                    size
                ))

    except BaseException:
        temporary.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        raise

    return public_record(get_record(media_id))

@router.get("/{media_id}/file")
def read_media(
    media_id: str,
    request: Request,
    download: bool = False
):
    item = get_record(media_id)
    if cloud_media.enabled():
        extension = Path(item["filename"]).suffix

        name = (
            "SwarmSim_" + item["mission_id"] + "_"
            + item["drone_id"] + "_" + media_id[:8]
            + extension
        )

        return cloud_media.read(
            item,
            download_name=name if download else None,
            byte_range=request.headers.get("range")
        )

    path = FILES / item["filename"]

    if not path.is_file():
        raise HTTPException(404, "Media file missing")

    extension = path.suffix

    name = (
        "SwarmSim_" + item["mission_id"] + "_"
        + item["drone_id"] + "_" + media_id[:8]
        + extension
    )

    return FileResponse(
        path,
        media_type=item["media_type"],
        filename=name if download else None,
        headers={"Cache-Control": "no-store"}
    )

@router.delete("/{media_id}")
def delete_media(media_id: str):
    if cloud_media.enabled():
        with write_lock:
            return cloud_media.delete(media_id)

    with write_lock:
        item = get_record(media_id)

        with database() as db:
            db.execute(
                "DELETE FROM media WHERE id=?",
                (media_id,)
            )

        (FILES / item["filename"]).unlink(
            missing_ok=True
        )

    return {"deleted": True, "id": media_id}
