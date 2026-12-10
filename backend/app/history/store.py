import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from . import cloud_store

ROOT = Path(__file__).resolve().parents[3]
DB = ROOT / "data/mission_history.db"

TERMINAL = {
    "COMPLETED", "FAILED", "ABORTED", "REJECTED"
}

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB), timeout=15)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS mission_history (
            mission_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            payload TEXT NOT NULL
        )
    """)
    return conn

def save(record):
    if cloud_store.enabled():
        return cloud_store.save(record)

    mid = record.get("mission_id")

    if not mid:
        raise ValueError("Missing mission ID")

    status = record.get("status", "UNKNOWN")

    payload = json.dumps(
        record,
        allow_nan=False,
        separators=(",", ":")
    )

    now = datetime.now(timezone.utc).isoformat()

    conn = connect()

    try:
        with conn:
            conn.execute("""
                INSERT INTO mission_history
                (mission_id, status, updated_at, payload)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(mission_id) DO UPDATE SET
                    status=excluded.status,
                    updated_at=excluded.updated_at,
                    payload=excluded.payload
                WHERE mission_history.status NOT IN
                    ('COMPLETED','FAILED','ABORTED','REJECTED')
            """, (mid, status, now, payload))
    finally:
        conn.close()

def get(mission_id):
    if cloud_store.enabled():
        return cloud_store.get(mission_id)

    conn = connect()

    try:
        row = conn.execute("""
            SELECT payload FROM mission_history
            WHERE mission_id=?
        """, (mission_id,)).fetchone()

        return json.loads(row[0]) if row else None
    finally:
        conn.close()

def list_records():
    if cloud_store.enabled():
        return cloud_store.list_records()

    conn = connect()

    try:
        rows = conn.execute("""
            SELECT payload FROM mission_history
            ORDER BY updated_at DESC
        """).fetchall()

        return [json.loads(row[0]) for row in rows]
    finally:
        conn.close()

def import_archive():
    folder = ROOT / "data/mission_archive"
    count = 0

    for path in folder.glob("*.json"):
        record = json.loads(path.read_text())
        record.setdefault("mission_id", path.stem)

        if record.get("status") in TERMINAL:
            save(record)
            count += 1

    return count
