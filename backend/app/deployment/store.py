import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DB_PATH = Path(os.environ.get("SWARMSIM_DEPLOYMENT_DB", ROOT / "data" / "deployments.db"))


class Store:
    """Durable deployment records. Every mutation runs in BEGIN IMMEDIATE so
    concurrent bind/lock/update calls are serialised across threads and
    processes."""

    def __init__(self, path=None):
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS deployments (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
                      "mission_id TEXT UNIQUE, payload TEXT NOT NULL)")

    def _conn(self):
        c = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def insert(self, record):
        c = self._conn()
        try:
            c.execute("INSERT INTO deployments VALUES (?,?,?,?)",
                      (record["id"], record["created_at"], record.get("mission_id"), json.dumps(record)))
        finally:
            c.close()

    def get(self, dep_id):
        c = self._conn()
        try:
            row = c.execute("SELECT payload FROM deployments WHERE id=?", (dep_id,)).fetchone()
        finally:
            c.close()
        return json.loads(row[0]) if row else None

    def get_by_mission(self, mission_id):
        c = self._conn()
        try:
            row = c.execute("SELECT payload FROM deployments WHERE mission_id=?", (mission_id,)).fetchone()
        finally:
            c.close()
        return json.loads(row[0]) if row else None

    def list(self, limit=100):
        c = self._conn()
        try:
            rows = c.execute("SELECT payload FROM deployments ORDER BY created_at DESC LIMIT ?", (int(limit),)).fetchall()
        finally:
            c.close()
        return [json.loads(r[0]) for r in rows]

    def mutate(self, dep_id, fn):
        """fn(record) -> new record (or raises). Atomic read-modify-write."""
        c = self._conn()
        try:
            c.execute("BEGIN IMMEDIATE")
            try:
                row = c.execute("SELECT payload FROM deployments WHERE id=?", (dep_id,)).fetchone()
                if row is None:
                    c.execute("ROLLBACK")
                    return None
                new = fn(json.loads(row[0]))
                c.execute("UPDATE deployments SET mission_id=?, payload=? WHERE id=?",
                          (new.get("mission_id"), json.dumps(new), dep_id))
                c.execute("COMMIT")
                return new
            except BaseException:
                try:
                    c.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        finally:
            c.close()
