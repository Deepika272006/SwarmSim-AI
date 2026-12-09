import json
import numpy as np

from pathlib import Path

from backend.app.exploration.joint_optimizer import JointOptimizer
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    optimizer = JointOptimizer()

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

    previous = json.loads(
        Path(
            "data/spatial_rerouting_report.json"
        ).read_text()
    )

    paths = {
        int(d): path
        for d, path in previous["paths"].items()
    }

    delays = {
        int(d): delay
        for d, delay in previous["delays"].items()
    }

    print("="*60)
    print("SWARMSIM AI - JOINT SPATIOTEMPORAL OPTIMIZATION")
    print("="*60)

    print("\nSearching joint route and timing combinations...")

    result = optimizer.resolve(
        paths, delays, safe, grid
    )

    print("\nTEST 1: CONFLICT REDUCTION")

    assert result["remaining_conflicts"] <= (
        result["initial_conflicts"]
    )

    print("TEST 1 PASSED")

    print("\nTEST 2: ENDPOINT PRESERVATION")

    for d, path in result["paths"].items():

        assert tuple(path[0]) == tuple(paths[d][0])
        assert tuple(path[-1]) == tuple(paths[d][-1])

    print("TEST 2 PASSED")

    print("\nTEST 3: GRID CLEARANCE")

    assert all(
        safe[r, c]
        for path in result["paths"].values()
        for r, c in path
    )

    print("TEST 3 PASSED")

    print("\nTEST 4: PATH CONNECTIVITY")

    for path in result["paths"].values():

        for a, b in zip(path, path[1:]):

            dr = abs(a[0]-b[0])
            dc = abs(a[1]-b[1])

            assert max(dr, dc) == 1

            if dr == 1 and dc == 1:

                assert safe[a[0], b[1]]
                assert safe[b[0], a[1]]

    print("TEST 4 PASSED")

    print("\nTEST 5: COMPLETE SWARM VALIDATION")

    assert len(result["paths"]) == 10
    assert len(result["pair_results"]) == 45

    assert all(
        0 <= delay <= 30
        for delay in result["delays"].values()
    )

    print("TEST 5 PASSED")

    print("\nOPTIMIZATION EVENTS")

    for event in result["events"]:
        print(event)

    print("\nFINAL RESULTS")

    print(
        "Candidates evaluated:",
        result["evaluated_candidates"]
    )

    print(
        "Initial conflicts:",
        result["initial_conflicts"]
    )

    print(
        "Remaining conflicts:",
        result["remaining_conflicts"]
    )

    print(
        "Minimum separation:",
        round(result["minimum_separation_m"], 3),
        "m"
    )

    print("Status:", result["status"])

    Path("data/joint_optimization_report.json").write_text(
        json.dumps(result, indent=2)
    )

    if result["status"] == "JOINT_PLAN_APPROVED":

        assert result["remaining_conflicts"] == 0
        assert result["minimum_separation_m"] >= 5-1e-9

        print("\nJOINT TRAJECTORY PLAN VERIFIED")

    else:

        print("\nPLAN REJECTED - DO NOT EXECUTE")

    print("\nALL JOINT OPTIMIZATION DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
