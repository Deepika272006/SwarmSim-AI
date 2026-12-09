from types import SimpleNamespace

from backend.app.swarm.safety_engine import SafetyEngine


engine = SafetyEngine()

positions = {
    1: {
        "north": 30.0,
        "east": 25.0,
        "altitude": 10.0,
        "vn": 2.0,
        "ve": 0.0,
        "vd": 0.0
    },
    2: {
        "north": 50.0,
        "east": 25.0,
        "altitude": 10.0,
        "vn": -2.0,
        "ve": 0.0,
        "vd": 0.0
    }
}

agents = {
    1: SimpleNamespace(
        connected=True,
        in_air=True
    ),
    2: SimpleNamespace(
        connected=True,
        in_air=True
    )
}

ages = {
    1: 0.2,
    2: 0.3
}

print("SCENARIO 1: PREDICTED COLLISION")

result = engine.evaluate(
    positions,
    agents,
    ages
)

assert result["status"] == "ANALYSIS_COMPLETE"
assert len(result["recommendations"]) == 1

for item in result["recommendations"]:

    print(f"Drone: D{item['drone_id']:02d}")
    print("Action:", item["action"])
    print("Status:", item["status"])

    assert item["status"] == "VALIDATED_CANDIDATE"

    print(
        "Predicted separation:",
        round(item["candidate"]["minimum_separation"], 2),
        "m"
    )

print("TEST PASSED")

print("\nSCENARIO 2: STALE TELEMETRY")

ages[2] = 8.0

result = engine.evaluate(positions, agents, ages)

assert result["status"] == "TELEMETRY_UNAVAILABLE"

print("Status:", result["status"])
print("TEST PASSED")

print("\nSCENARIO 3: EXISTING CRITICAL PROXIMITY")

ages[2] = 0.3
positions[2]["north"] = 31.0

result = engine.evaluate(positions, agents, ages)

assert result["recommendations"][0]["status"] == "NO_SAFE_CANDIDATE"

print("Status:", result["recommendations"][0]["status"])
print("TEST PASSED")

print("\nSCENARIO 4: SAFE SEPARATION")

positions[2]["north"] = 50.0
positions[2]["altitude"] = 20.0

result = engine.evaluate(positions, agents, ages)

assert len(result["recommendations"]) == 0

print("No avoidance required")
print("TEST PASSED")

print("\nALL SAFETY ENGINE TESTS PASSED")
