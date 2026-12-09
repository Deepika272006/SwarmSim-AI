import json
import numpy as np

from pathlib import Path

from backend.app.exploration.trajectory_detector import TrajectoryDetector
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    detector = TrajectoryDetector()

    print("="*60)
    print("SWARMSIM AI - TRAJECTORY CONFLICT DETECTION")
    print("="*60)

    print("\nTEST 1: SAFE PARALLEL MOVEMENT")

    a = detector.build_trajectory(
        [(50, 50), (60, 50)], grid
    )

    b = detector.build_trajectory(
        [(50, 56), (60, 56)], grid
    )

    result = detector.compare(a, b)

    assert not result["conflict"]

    assert np.isclose(
        result["minimum_distance_m"], 6.0
    )

    print("TEST 1 PASSED")

    print("\nTEST 2: HEAD-ON CONFLICT")

    b = detector.build_trajectory(
        [(60, 50), (50, 50)], grid
    )

    result = detector.compare(a, b)

    assert result["conflict"]

    assert np.isclose(
        result["minimum_distance_m"], 0.0
    )

    print("TEST 2 PASSED")

    print("\nTEST 3: CROSSING TRAJECTORIES")

    b = detector.build_trajectory(
        [(55, 45), (55, 55)], grid
    )

    result = detector.compare(a, b)

    assert result["conflict"]

    assert np.isclose(
        result["closest_time_s"], 2.5
    )

    print("TEST 3 PASSED")

    print("\nTEST 4: STATIONARY DRONE")

    b = detector.build_trajectory(
        [(55, 50)], grid
    )

    result = detector.compare(a, b)

    assert result["conflict"]

    print("TEST 4 PASSED")

    print("\nTEST 5: EXACT SEPARATION LIMIT")

    b = detector.build_trajectory(
        [(50, 55), (60, 55)], grid
    )

    result = detector.compare(a, b)

    assert not result["conflict"]

    assert np.isclose(
        result["minimum_distance_m"], 5.0
    )

    print("TEST 5 PASSED")

    print("\nTEST 6: SWARM TRAJECTORY ANALYSIS")

    allocation = json.loads(
        Path(
            "data/formation_exploration_routes.json"
        ).read_text()
    )

    formation = json.loads(
        Path(
            "data/safe_swarm_formation.json"
        ).read_text()
    )

    trajectories = {}

    for a in allocation["assignments"]:

        trajectories[a["drone_id"]] = (
            detector.build_trajectory(
                a["path"], grid
            )
        )

    for p in formation["positions"]:

        drone_id = p["drone_id"]

        if drone_id not in trajectories:

            trajectories[drone_id] = (
                detector.build_trajectory(
                    [(p["row"], p["col"])],
                    grid
                )
            )

    results = detector.detect(trajectories)

    assert len(trajectories) == 10
    assert len(results) == 45

    conflicts = [
        r for r in results
        if r["conflict"]
    ]

    print("Drones analyzed:", len(trajectories))
    print("Drone pairs analyzed:", len(results))
    print("Conflicting pairs:", len(conflicts))
    print("Safe pairs:", len(results)-len(conflicts))

    print("\nDETECTED TRAJECTORY CONFLICTS")

    for r in conflicts:

        print(
            f"D{r['drone_1']:02d} vs "
            f"D{r['drone_2']:02d} | "
            f"Minimum distance: "
            f"{r['minimum_distance_m']:.2f} m | "
            f"Time: {r['closest_time_s']:.2f} s"
        )

    minimum = min(
        r["minimum_distance_m"]
        for r in results
    )

    print(
        f"\nGlobal minimum separation: "
        f"{minimum:.2f} m"
    )

    Path("data/trajectory_conflict_report.json").write_text(
        json.dumps({
            "total_pairs": len(results),
            "conflicting_pairs": len(conflicts),
            "minimum_separation_m": minimum,
            "results": results
        }, indent=2)
    )

    print("TEST 6 COMPLETED")

    print("\nALL TRAJECTORY DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
