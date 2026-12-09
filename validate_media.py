import json
import hashlib
from pathlib import Path
from collections import Counter, defaultdict
from urllib.request import urlopen

BASE = "http://127.0.0.1:8000"

with urlopen(BASE + "/api/media", timeout=15) as r:
    items = json.load(r)

counts = Counter()
hashes = defaultdict(list)
results = []

for item in items:
    mid = item["id"]
    path = Path("data/media/files") / item["filename"]

    try:
        assert path.is_file(), "Missing physical file"

        data = path.read_bytes()

        assert len(data) == item["size"], "Size mismatch"

        if item["media_type"] == "image/png":
            assert data.startswith(b"\x89PNG\r\n\x1a\n")
        elif item["media_type"] == "video/webm":
            assert data.startswith(b"\x1a\x45\xdf\xa3")
        else:
            raise ValueError("Unsupported format")

        digest = hashlib.sha256(data).hexdigest()

        with urlopen(BASE + item["url"], timeout=30) as r:
            assert r.read() == data, "API content mismatch"

        with urlopen(
            BASE + item["download_url"], timeout=30
        ) as r:
            assert "attachment" in r.headers.get(
                "Content-Disposition", ""
            )
            assert r.read() == data

        counts[
            item["camera_type"],
            item["media_type"]
        ] += 1

        hashes[digest].append(mid)

        results.append({
            "id": mid,
            "status": "PASS",
            "sha256": digest,
            "metadata": item
        })

        print(
            "PASS |",
            item["camera_type"],
            item["media_type"],
            item["mission_id"],
            "|", item["duration"], "s"
        )

    except Exception as e:
        results.append({
            "id": mid,
            "status": "FAIL",
            "error": str(e)
        })
        print("FAIL |", mid, str(e))

print("\n===== MEDIA SUMMARY =====")

for camera in ("geographical", "synthetic"):
    for kind in ("image/png", "video/webm"):
        print(camera, kind, counts[camera, kind])

duplicates = [
    ids for ids in hashes.values()
    if len(ids) > 1
]

print("\nIdentical content groups:", len(duplicates))

for group in duplicates:
    print("Identical files:", group)

passed = sum(
    r["status"] == "PASS" for r in results
)

failed = len(results) - passed

print("\nTotal:", len(results))
print("Passed:", passed)
print("Failed:", failed)

report = {
    "total": len(results),
    "passed": passed,
    "failed": failed,
    "duplicate_groups": duplicates,
    "records": results
}

Path(
    "results/validation/media_validation.json"
).write_text(json.dumps(report, indent=2))

print("\nMEDIA VALIDATION REPORT SAVED")

raise SystemExit(1 if failed else 0)
