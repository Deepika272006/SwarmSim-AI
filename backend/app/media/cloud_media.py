import json
from urllib.request import Request, urlopen
from urllib.parse import quote
from urllib.error import HTTPError, URLError

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from backend.app.history import cloud_store

BUCKET = "swarm-media"

enabled = cloud_store.enabled


def metadata(method="GET", params=None, payload=None):
    try:
        return cloud_store.request(
            method=method,
            params=params,
            payload=payload,
            table="media"
        )
    except RuntimeError:
        raise HTTPException(
            503, "Cloud media database unavailable"
        ) from None


def object_request(method, filename, data=None,
                   mime=None, byte_range=None):

    url, key = cloud_store.credentials()

    prefix = (
        "/storage/v1/object/authenticated/"
        if method == "GET"
        else "/storage/v1/object/"
    )

    endpoint = (
        url + prefix + BUCKET + "/"
        + quote(filename, safe="")
    )

    headers = {"apikey": key}

    if mime:
        headers["Content-Type"] = mime

    if method == "POST":
        headers["x-upsert"] = "false"

    if byte_range:
        headers["Range"] = byte_range

    request = Request(
        endpoint,
        data=data,
        headers=headers,
        method=method
    )

    try:
        return urlopen(request, timeout=60)

    except HTTPError as error:
        if error.code == 416:
            raise HTTPException(416, "Invalid byte range")
        raise HTTPException(
            502,
            f"Cloud storage request failed: HTTP {error.code}"
        ) from None

    except (URLError, TimeoutError):
        raise HTTPException(
            503, "Cloud storage unavailable"
        ) from None


def list_records(mission_id="", camera_type=""):
    records = []
    offset = 0

    while True:
        params = {
            "select": "*",
            "order": "created_at.desc,id.asc",
            "limit": "100",
            "offset": str(offset)
        }

        if mission_id:
            params["mission_id"] = "eq." + mission_id

        if camera_type:
            params["camera_type"] = "eq." + camera_type

        rows = metadata(params=params)

        if not rows:
            break

        records.extend(rows)
        offset += len(rows)

    return records


def get_record(media_id):
    rows = metadata(params={
        "id": "eq." + media_id,
        "select": "*",
        "limit": "1"
    })

    if not rows:
        raise HTTPException(404, "Media not found")

    return rows[0]


def save(record, path):
    with object_request(
        "POST",
        record["filename"],
        data=path.read_bytes(),
        mime=record["media_type"]
    ):
        pass

    try:
        metadata(method="POST", payload=record)

    except Exception:
        # Preserve uploaded data if database outcome
        # is uncertain; do not destroy a valid capture.
        raise

    return record


def read(item, download_name=None, byte_range=None):

    response = object_request(
        "GET",
        item["filename"],
        byte_range=byte_range
    )

    headers = {"Cache-Control": "no-store"}

    for name in (
        "Content-Length",
        "Content-Range",
        "Accept-Ranges"
    ):
        value = response.headers.get(name)
        if value:
            headers[name] = value

    if download_name:
        headers["Content-Disposition"] = (
            f'attachment; filename="{download_name}"'
        )

    def chunks():
        try:
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            response.close()

    return StreamingResponse(
        chunks(),
        status_code=response.status,
        media_type=item["media_type"],
        headers=headers
    )


def delete(media_id):
    item = get_record(media_id)

    url, key = cloud_store.credentials()

    req = Request(
        url + "/storage/v1/object/" + BUCKET,
        data=json.dumps({
            "prefixes": [item["filename"]]
        }).encode("utf-8"),
        headers={
            "apikey": key,
            "Content-Type": "application/json"
        },
        method="DELETE"
    )

    try:
        with urlopen(req, timeout=30):
            pass
    except (HTTPError, URLError, TimeoutError):
        raise HTTPException(
            502, "Cloud media deletion failed"
        ) from None

    metadata(
        method="DELETE",
        params={"id": "eq." + media_id}
    )

    return {"deleted": True, "id": media_id}
