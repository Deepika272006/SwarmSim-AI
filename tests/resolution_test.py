from backend.app.swarm.resolution_planner import ResolutionPlanner


planner = ResolutionPlanner()

positions = {
    1: {
        "north": 0.0,
        "east": 0.0,
        "altitude": 10.0,
        "vn": 2.0,
        "ve": 0.0,
        "vd": 0.0
    },
    2: {
        "north": 20.0,
        "east": 0.0,
        "altitude": 10.0,
        "vn": -2.0,
        "ve": 0.0,
        "vd": 0.0
    }
}

result = planner.resolve(2, positions)

print("CONFLICT RESOLUTION ANALYSIS\n")

for option in result["options"]:

    print(
        f"{option['action']:15s} | "
        f"Predicted minimum separation: "
        f"{option['minimum_separation']:.2f} m"
    )

print("\nStatus:", result["status"])

selected = result["selected"]

assert selected is not None

print("Selected action:", selected["action"])

print(
    "Predicted separation:",
    round(selected["minimum_separation"], 2),
    "m"
)

assert selected["minimum_separation"] >= 5.0
assert selected["action"] != "HOLD"

print("\nSCENARIO 1 PASSED")

positions[2]["north"] = 1.0

result = planner.resolve(2, positions)

assert result["selected"] is None

print("\nSCENARIO 2: EXISTING CRITICAL PROXIMITY")
print("Status:", result["status"])
print("SCENARIO 2 PASSED")

print("\nALL RESOLUTION PLANNER TESTS PASSED")
