import json
from urllib.request import urlopen
from pathlib import Path
from datetime import datetime, timezone

BASE = "http://127.0.0.1:8000"
results = []

def check(name, fn):
    try:
        fn()
        results.append({"test": name, "status": "PASS"})
        print("PASS |", name)
    except Exception as e:
        results.append({
            "test": name,
            "status": "FAIL",
            "error": str(e)
        })
        print("FAIL |", name, "|", e)

def fetch(path):
    with urlopen(BASE + path, timeout=15) as r:
        assert r.status == 200
        return json.load(r)

def page(path):
    with urlopen(BASE + path, timeout=15) as r:
        assert r.status == 200
        assert len(r.read()) > 0

routes = {
    "Homepage": "/home",
    "Technology": "/geospatial/technology.html",
    "Scenarios": "/geospatial/scenarios.html",
    "Deployment": "/deployment-planner",
    "Command Center": "/command-center",
    "Synthetic Camera": "/geospatial/camera/index.html",
    "Geographical Camera": "/geospatial/camera/geographic.html",
    "Visual Intelligence": "/geospatial/intelligence.html",
    "Analytics": "/geospatial/analytics.html",
    "Mission History": "/geospatial/history.html",
    "Architecture": "/geospatial/architecture.html",
    "About": "/geospatial/about.html",
    "API Documentation": "/docs",
    "Shared Navigation": "/geospatial/shared/swarmsim-nav.js",
    "Benchmark Charts": "/geospatial/shared/benchmarks.js",
    "Design System": "/geospatial/shared/swarmsim-design.css"
}

for name, path in routes.items():
    check(name, lambda p=path: page(p))

def deployment_test():
    config = fetch("/api/deployments/config")
    assert isinstance(config, dict)
    assert config

def mission_test():
    records = fetch("/api/missions")
    assert isinstance(records, list)

def archive_test():
    records = fetch("/api/history")
    assert isinstance(records, list)
    assert records, "No archived missions"

def restored_mission_test():
    record = fetch(
        "/api/history/SWARM-a351b12d5f"
    )

    assert record["status"] == "COMPLETED"
    assert record.get("telemetry")
    assert record.get("report")
    assert len(record["telemetry"]["drones"]) == 10

def telemetry_test():
    record = fetch(
        "/api/history/SWARM-a351b12d5f"
    )

    telemetry = record["telemetry"]

    for drone in telemetry["drones"]:
        assert "battery" in drone
        assert 0 <= drone["battery"] <= 100
        assert "altitude" in drone
        assert "north" in drone
        assert "east" in drone

def recovery_test():
    record = fetch(
        "/api/history/SWARM-a351b12d5f"
    )

    telemetry = record["telemetry"]

    assert len(telemetry["recovery_history"]) >= 1
    assert len(telemetry["network_healing"]) >= 1

def safety_test():
    record = fetch(
        "/api/history/SWARM-a351b12d5f"
    )

    separation = record["report"]["minimum_separation_m"]

    assert separation >= 5.0

check("Deployment configuration", deployment_test)
check("Mission API", mission_test)
check("Permanent archive", archive_test)
check("Archived mission restoration", restored_mission_test)
check("Drone telemetry integrity", telemetry_test)
check("Recorded recovery and healing", recovery_test)
check("Recorded minimum separation", safety_test)

passed = sum(r["status"] == "PASS" for r in results)
failed = len(results) - passed

report = {
    "project": "SwarmSim AI",
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "total": len(results),
    "passed": passed,
    "failed": failed,
    "results": results
}

path = Path("results/validation/final_validation.json")
path.write_text(json.dumps(report, indent=2))

print("\n" + "=" * 45)
print("SWARMSIM AI VALIDATION")
print("=" * 45)
print("Total tests:", len(results))
print("Passed:", passed)
print("Failed:", failed)
print("Report:", path)

raise SystemExit(1 if failed else 0)
