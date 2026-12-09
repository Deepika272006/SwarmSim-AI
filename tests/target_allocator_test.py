import json
import numpy as np
from pathlib import Path

from backend.app.exploration.target_allocator import TargetAllocator
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    allocator = TargetAllocator()

    targets = json.loads(
        Path("data/exploration_targets.json").read_text()
    )

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    positions = [
        (0, 0), (3, 0), (6, 0),
        (0, 3), (3, 3), (6, 3),
        (9, 0), (9, 3), (12, 0),
        (12, 3)
    ]

    drones = [
        {
            "drone_id": i + 1,
            "north": n,
            "east": e,
            "battery": 100.0,
            "available": True,
            "telemetry_fresh": True
        }
        for i, (n, e) in enumerate(positions)
    ]

    print("="*60)
    print("SWARMSIM AI - AUTONOMOUS TARGET ALLOCATION")
    print("="*60)

    print("\nTEST 1: EMPTY TARGET LIST")

    result = allocator.allocate(
        drones, [], probabilities, grid
    )

    assert len(result["assignments"]) == 0
    assert len(result["standby_drones"]) == 10

    print("TEST 1 PASSED")

    print("\nTEST 2: MULTI-DRONE ALLOCATION")

    result = allocator.allocate(
        drones, targets, probabilities, grid
    )

    assignments = result["assignments"]

    assert len(assignments) == 6
    assert len(result["standby_drones"]) == 4

    print("Assigned drones:", len(assignments))
    print("Standby drones:", result["standby_drones"])
    print("Total bids:", result["total_bids"])

    print("TEST 2 PASSED")

    print("\nTEST 3: DUPLICATE PREVENTION")

    drone_ids = [a["drone_id"] for a in assignments]
    target_ids = [a["target_id"] for a in assignments]

    assert len(drone_ids) == len(set(drone_ids))
    assert len(target_ids) == len(set(target_ids))

    print("No duplicate assignments")
    print("TEST 3 PASSED")

    print("\nTEST 4: GEOFENCE COMPLIANCE")

    assert all(
        -20 <= a["north"] <= 100
        and 0 <= a["east"] <= 150
        for a in assignments
    )

    print("TEST 4 PASSED")

    print("\nTEST 5: FAILED DRONE REALLOCATION")

    failed_id = assignments[0]["drone_id"]

    modified = [
        {
            **d,
            "available": False
        }
        if d["drone_id"] == failed_id
        else d.copy()
        for d in drones
    ]

    recovered = allocator.allocate(
        modified, targets, probabilities, grid
    )

    assert all(
        a["drone_id"] != failed_id
        for a in recovered["assignments"]
    )

    assert len(recovered["assignments"]) == 6

    print("Unavailable drone:", failed_id)
    print("All six targets reassigned successfully")
    print("TEST 5 PASSED")

    print("\nTEST 6: BATTERY AND TELEMETRY FILTERING")

    modified = [d.copy() for d in drones]

    modified[0]["battery"] = 15
    modified[1]["telemetry_fresh"] = False

    filtered = allocator.allocate(
        modified, targets, probabilities, grid
    )

    assert all(
        a["drone_id"] not in [1, 2]
        for a in filtered["assignments"]
    )

    print("Low-battery and stale drones excluded")
    print("TEST 6 PASSED")

    print("\nFINAL EXPLORATION ASSIGNMENTS")

    for a in assignments:

        print(
            f"Drone {a['drone_id']:02d} -> "
            f"Target {a['target_id']:02d} | "
            f"Gain: {a['information_gain_bits']:.2f} bits | "
            f"Distance: {a['distance_m']:.2f} m | "
            f"Utility: {a['utility']:.4f}"
        )

    print("\nStandby:", result["standby_drones"])
    print("Unassigned targets:", result["unassigned_targets"])
    print("Total utility:", result["total_utility"])

    Path("data/exploration_assignments.json").write_text(
        json.dumps(result, indent=2)
    )

    print("\nALL TARGET ALLOCATION TESTS PASSED")


if __name__ == "__main__":
    main()
