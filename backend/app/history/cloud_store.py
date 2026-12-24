import json
import os

from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlsplit
from urllib.error import HTTPError, URLError


def enabled():
    if os.getenv("SWARMSIM_PUBLIC_DEMO", "0") == "1":
        return False

    return (
        os.getenv("SWARMSIM_CLOUD", "0") == "1"
        or os.getenv("RENDER", "").lower() == "true"
        or os.getenv("SWARMSIM_SUPABASE", "0") == "1"
    )


def credentials():
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()

    if not url or not key:
        raise RuntimeError(
            "Supabase credentials are missing"
        )

    parsed = urlsplit(url)

    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".supabase.co")
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
        or parsed.port
    ):
        raise RuntimeError("Invalid Supabase project URL")

    if not key.startswith("sb_secret_"):
        raise RuntimeError("Invalid Supabase secret key type")

    return url, key


def request(method="GET", params=None, payload=None, prefer=None,
            table="mission_history"):
    url, key = credentials()

    if table not in {"mission_history", "deployments", "media"}:
        raise ValueError("Unsupported storage table")

    endpoint = url + "/rest/v1/" + table

    if params:
        endpoint += "?" + urlencode(params)

    headers = {
        "apikey": key,
        "Accept": "application/json",
        "Content-Type": "application/json"
    }

    if prefer:
        headers["Prefer"] = prefer

    data = None

    if payload is not None:
        data = json.dumps(
            payload,
            allow_nan=False,
            separators=(",", ":")
        ).encode("utf-8")

    req = Request(
        endpoint,
        data=data,
        headers=headers,
        method=method
    )

    try:
        with urlopen(req, timeout=15) as response:
            body = response.read()

            return json.loads(body) if body else None

    except HTTPError as error:
        raise RuntimeError(
            f"Supabase request failed: HTTP {error.code}"
        ) from None

    except URLError:
        raise RuntimeError(
            "Supabase connection unavailable"
        ) from None


def save(record):
    mid = record.get("mission_id")
    status = record.get("status")

    if not mid:
        raise ValueError("Missing mission ID")

    if status not in {
        "COMPLETED", "ABORTED", "FAILED", "REJECTED"
    }:
        raise ValueError("Mission is not terminal")

    row = {
        "mission_id": mid,
        "status": status,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "payload": record
    }

    request(
        method="POST",
        params={"on_conflict": "mission_id"},
        payload=row,
        prefer="resolution=ignore-duplicates,return=minimal"
    )


def get(mission_id):
    rows = request(
        params={
            "mission_id": f"eq.{mission_id}",
            "select": "payload",
            "limit": "1"
        }
    )

    return rows[0]["payload"] if rows else None


def list_records():
    records = []
    offset = 0
    page_size = 100

    while True:
        rows = request(
            params={
                "select": "payload",
                "order": "updated_at.desc,mission_id.asc",
                "limit": str(page_size),
                "offset": str(offset)
            }
        )

        if not rows:
            break

        records.extend(row["payload"] for row in rows)

        offset += len(rows)

    return records
