from backend.app.swarm.separation_monitor import SeparationMonitor


monitor = SeparationMonitor()

positions = {
    1: {
        "north": 30.0,
        "east": 0.0,
        "altitude": 10.0
    },
    2: {
        "north": 30.0,
        "east": 0.0,
        "altitude": 13.0
    },
    3: {
        "north": 50.0,
        "east": 25.0,
        "altitude": 16.0
    },
    4: {
        "north": 31.0,
        "east": 0.0,
        "altitude": 10.0
    }
}

results = monitor.evaluate(positions)

for result in results:

    print(
        f"D{result['drone_1']:02d} - "
        f"D{result['drone_2']:02d} | "
        f"Distance: {result['distance']:.2f} m | "
        f"{result['status']}"
    )

print("\nTotal pairs:", len(results))

print(
    "Minimum separation:",
    monitor.minimum_distance,
    "m"
)

assert len(results) == 6
assert results[0]["status"] == "CRITICAL"
assert any(r["status"] == "WARNING" for r in results)
assert any(r["status"] == "SAFE" for r in results)

print("\nSEPARATION MONITOR TEST PASSED")
