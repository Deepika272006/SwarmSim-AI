import sqlite3

from backend.app.history.cloud_store import request


class CloudStore:

    def _request(self, **kwargs):
        try:
            return request(
                table="deployments",
                **kwargs
            )
        except RuntimeError as exc:
            if str(exc) == "Supabase request failed: HTTP 409":
                raise sqlite3.IntegrityError(
                    "Deployment uniqueness conflict"
                ) from None
            raise

    def insert(self, record):
        self._request(
            method="POST",
            payload={
                "id": record["id"],
                "created_at": record["created_at"],
                "mission_id": record.get("mission_id"),
                "payload": record,
                "revision": 0
            },
            prefer="return=minimal"
        )

    def get(self, dep_id):
        rows = self._request(
            params={
                "id": f"eq.{dep_id}",
                "select": "payload",
                "limit": "1"
            }
        )

        return rows[0]["payload"] if rows else None

    def get_by_mission(self, mission_id):
        rows = self._request(
            params={
                "mission_id": f"eq.{mission_id}",
                "select": "payload",
                "limit": "1"
            }
        )

        return rows[0]["payload"] if rows else None

    def list(self, limit=100):
        rows = self._request(
            params={
                "select": "payload",
                "order": "created_at.desc,id.asc",
                "limit": str(int(limit))
            }
        )

        return [row["payload"] for row in rows]

    def mutate(self, dep_id, fn):

        for attempt in range(8):

            rows = self._request(
                params={
                    "id": f"eq.{dep_id}",
                    "select": "payload,revision",
                    "limit": "1"
                }
            )

            if not rows:
                return None

            row = rows[0]
            revision = row["revision"]

            new = fn(row["payload"])

            updated = self._request(
                method="PATCH",
                params={
                    "id": f"eq.{dep_id}",
                    "revision": f"eq.{revision}"
                },
                payload={
                    "mission_id": new.get("mission_id"),
                    "payload": new,
                    "revision": revision + 1
                },
                prefer="return=representation"
            )

            if updated:
                return updated[0]["payload"]

        raise RuntimeError(
            "Concurrent deployment update; retry operation"
        )
