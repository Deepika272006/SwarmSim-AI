import json
import sys
import hashlib
from pathlib import Path
from urllib.request import urlopen

BASE = "http://127.0.0.1:8000"
FILE = Path("results/validation/persistence_before.json")

def get(path):
    with urlopen(BASE + path, timeout=20) as r:
        return json.load(r)

def snapshot():
    from backend.app.history import store

    media = get("/api/media")
    archive = store.list_records()
    missions = get("/api/missions")

    hashes = {}

    for item in media:
        path = Path("data/media/files") / item["filename"]
        hashes[item["id"]] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

    return {
        "media": media,
        "media_hashes": hashes,
        "archive": archive,
        "missions": missions
    }

if len(sys.argv) != 2:
    raise SystemExit("Use before or after")

mode = sys.argv[1]

if mode == "before":
    data = snapshot()

    FILE.write_text(json.dumps(data, indent=2))

    print("Media files:", len(data["media"]))
    print("Archived missions:", len(data["archive"]))
    print("Mission API response:")
    print(json.dumps(data["missions"], indent=2)[:3000])
    print("\nBEFORE RESTART SNAPSHOT SAVED")

elif mode == "after":
    before = json.loads(FILE.read_text())
    after = snapshot()

    checks = []

    def check(name, condition):
        checks.append({
            "name": name,
            "passed": condition
        })
        print("PASS" if condition else "FAIL", "|", name)

    check(
        "Media records preserved",
        before["media"] == after["media"]
    )

    check(
        "Media file contents preserved",
        before["media_hashes"] == after["media_hashes"]
    )

    check(
        "Archived mission records preserved",
        before["archive"] == after["archive"]
    )

    check(
        "Mission API records preserved",
        before["missions"] == after["missions"]
    )

    passed = sum(c["passed"] for c in checks)

    report = {
        "passed": passed,
        "failed": len(checks) - passed,
        "checks": checks
    }

    Path(
        "results/validation/persistence_after.json"
    ).write_text(json.dumps(report, indent=2))

    print("\nPassed:", passed)
    print("Failed:", len(checks) - passed)

    raise SystemExit(
        0 if passed == len(checks) else 1
    )

else:
    raise SystemExit("Invalid mode")
