import json
import numpy as np

from pathlib import Path

from backend.app.exploration.safe_route_planner import SafeRoutePlanner
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    planner = SafeRoutePlanner()

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    targets = json.loads(
        Path(
            "data/safe_observation_targets.json"
        ).read_text()
    )["targets"]

    positions = [
        (0, 0), (3, 0), (6, 0),
        (0, 3), (3, 3), (6, 3),
        (9, 0), (9, 3), (12, 0),
        (12, 3)
    ]

    drones = [
        {
            "drone_id": i+1,
            "north": n,
            "east": e,
            "battery": 100.0,
            "available": True,
            "telemetry_fresh": True
        }
        for i, (n, e) in enumerate(positions)
    ]

    print("="*60)
    print("SWARMSIM AI - CLEARANCE AWARE ROUTING")
    print("="*60)

    result = planner.allocate(
        drones, targets, probabilities, grid
    )

    assignments = result["assignments"]

    safe = planner.validator.build_safe_map(
        probabilities, grid
    )

    print("\nTEST 1: UNSAFE START REJECTION")

    blocked = result["blocked_start_drones"]

    assert {1, 2, 3, 7, 9}.issubset(blocked)

    assert all(
        a["drone_id"] not in blocked
        for a in assignments
    )

    print("Blocked drones:", blocked)
    print("TEST 1 PASSED")

    print("\nTEST 2: SAFE ROUTE GENERATION")

    assert len(assignments) > 0

    print("Valid bids:", result["valid_bids"])
    print("Assigned drones:", len(assignments))

    print("TEST 2 PASSED")

    print("\nTEST 3: FULL PATH CLEARANCE")

    for a in assignments:

        assert all(
            safe[r, c]
            for r, c in a["path"]
        )

    print("All assigned path cells approved")
    print("TEST 3 PASSED")

    print("\nTEST 4: UNIQUE ASSIGNMENTS")

    assert len({
        a["drone_id"] for a in assignments
    }) == len(assignments)

    assert len({
        a["target_id"] for a in assignments
    }) == len(assignments)

    print("TEST 4 PASSED")

    print("\nTEST 5: PATH ENDPOINT VALIDATION")

    for a in assignments:

        n, e = positions[a["drone_id"]-1]

        assert tuple(a["path"][0]) == (
            grid.world_to_grid(n, e)
        )

        assert tuple(a["path"][-1]) == (
            a["row"], a["col"]
        )

    print("TEST 5 PASSED")

    print("\nTEST 6: FAILURE REALLOCATION")

    failed = assignments[0]["drone_id"]

    modified = [
        {**d, "available": False}
        if d["drone_id"] == failed
        else d.copy()
        for d in drones
    ]

    recovered = planner.allocate(
        modified, targets, probabilities, grid
    )

    assert all(
        a["drone_id"] != failed
        for a in recovered["assignments"]
    )

    print("Unavailable drone:", failed)

    print(
        "Remaining assignments:",
        len(recovered["assignments"])
    )

    print("TEST 6 PASSED")

    print("\nCLEARANCE APPROVED ASSIGNMENTS")

    for a in assignments:

        print(
            f"D{a['drone_id']:02d} -> "
            f"T{a['target_id']:02d} | "
            f"Distance: {a['path_distance_m']:.2f} m | "
            f"Utility: {a['utility']:.4f} | "
            f"CLEARANCE PASSED"
        )

    print("\nStandby:", result["standby_drones"])

    print(
        "Unassigned targets:",
        result["unassigned_targets"]
    )

    print(
        f"Total safe route distance: "
        f"{result['total_distance_m']:.2f} m"
    )

    Path("data/safe_exploration_routes.json").write_text(
        json.dumps(result, indent=2)
    )

    print("\nALL SAFE ROUTE TESTS PASSED")


if __name__ == "__main__":
    main()
