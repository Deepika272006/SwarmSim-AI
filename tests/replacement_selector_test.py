from backend.app.swarm.replacement_selector import ReplacementSelector

selector = ReplacementSelector()

target = {
    "north": 40.0,
    "east": 25.0
}

def candidate(battery, north, east, workload,
              health="HEALTHY", available=True,
              fresh=True):

    return {
        "battery": battery,
        "north": north,
        "east": east,
        "workload": workload,
        "health": health,
        "available": available,
        "telemetry_fresh": fresh
    }

candidates = {
    1: candidate(95, 35, 20, 0),
    2: candidate(90, 40, 25, 1, "DISCONNECTED"),
    3: candidate(80, 60, 50, 1),
    4: candidate(20, 40, 25, 0),
    5: candidate(100, 0, 0, 0),
    6: candidate(100, 40, 25, 0, fresh=False),
    7: candidate(100, 40, 25, 0, available=False)
}

result = selector.select(2, target, candidates)

print("=" * 65)
print("SWARMSIM AI - INTELLIGENT REPLACEMENT SELECTION")
print("=" * 65)

print("\nTarget: N=40 m, E=25 m")
print("Failed drone: D02")

print("\nCANDIDATE RANKINGS")

for rank, item in enumerate(result["rankings"], 1):

    print(
        f"Rank {rank} | "
        f"D{item['drone_id']:02d} | "
        f"Score: {item['score']:.4f} | "
        f"Battery: {item['battery']}% | "
        f"Distance: {item['distance']:.2f} m | "
        f"Workload: {item['workload']}"
    )

assert result["selected"]["drone_id"] == 1

assert {
    item["drone_id"] for item in result["rankings"]
} == {1, 3, 5}

print("\nSELECTED REPLACEMENT: D01")
print("TEST 1 PASSED: Automatic replacement selection")

print("TEST 2 PASSED: Failed, low-battery, stale and unavailable drones excluded")

for drone in candidates.values():
    drone["available"] = False

result = selector.select(2, target, candidates)

assert result["selected"] is None

print("TEST 3 PASSED: No eligible replacement handling")

print("\nALL REPLACEMENT SELECTION TESTS PASSED")
