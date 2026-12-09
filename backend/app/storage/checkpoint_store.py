import sqlite3
import json
import time
from pathlib import Path


class CheckpointStore:

    def __init__(self, database="data/swarm_state.db"):

        self.database = database

        Path(database).parent.mkdir(
            parents=True, exist_ok=True
        )

        with sqlite3.connect(self.database) as conn:

            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS mission_checkpoints (
                    mission_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)

    def save(self, mission_id, tracker):

        state = {
            "schema_version": 1,
            "regions": tracker.regions,
            "events": tracker.events
        }

        payload = json.dumps(state, allow_nan=False)

        with sqlite3.connect(self.database) as conn:

            conn.execute("PRAGMA synchronous=FULL")

            conn.execute("""
                INSERT INTO mission_checkpoints
                (mission_id, state, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(mission_id)
                DO UPDATE SET
                    state = excluded.state,
                    updated_at = excluded.updated_at
            """, (
                mission_id,
                payload,
                time.time()
            ))

    def load(self, mission_id):

        with sqlite3.connect(self.database) as conn:

            row = conn.execute("""
                SELECT state
                FROM mission_checkpoints
                WHERE mission_id = ?
            """, (mission_id,)).fetchone()

        if row is None:
            return None

        state = json.loads(row[0])

        if state.get("schema_version") != 1:
            raise ValueError("Unsupported checkpoint version")

        return state

    def restore(self, mission_id, tracker):

        state = self.load(mission_id)

        if state is None:
            return False

        tracker.regions = state["regions"]
        tracker.events = state["events"]

        return True

    def list_checkpoints(self):

        with sqlite3.connect(self.database) as conn:

            rows = conn.execute("""
                SELECT mission_id, updated_at
                FROM mission_checkpoints
                ORDER BY updated_at DESC
            """).fetchall()

        return [
            {
                "mission_id": row[0],
                "updated_at": row[1]
            }
            for row in rows
        ]
