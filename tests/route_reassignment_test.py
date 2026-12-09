import json
import numpy as np

from pathlib import Path

from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.exploration.route_reassignment import RouteReassignment
from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler


def main():

    grid = OccupancyGrid()
    remapper = RouteReassignment()
    scheduler = TrajectoryScheduler()
    detector = scheduler.detector

    optimized = json.loads(
        Path(
            "data/optimized_formation_assignment.json"
        ).read_text()
    )

    adaptive = json.loads(
        Path(
            "data/adaptive_formation_report.json"
        ).read_text()
    )

    selected = next(
        r for r in adaptive["results"]
        if r["formation_spacing_m"] == 9
    )

    assert selected["schedule"]["status"] == (
        "SCHEDULE_APPROVED"
    )

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

    result = remapper.remap(
        optimized, selected
    )

    print("="*60)
    print("SWARMSIM AI - EXPLORATION ROUTE REASSIGNMENT")
    print("="*60)

    print("\nTEST 1: TARGET PRESERVATION")

    old_targets = {
        a["target_id"]
        for a in selected["allocation"]["assignments"]
    }

    new_targets = {
        a["target_id"]
        for a in result["assignments"]
    }

    assert old_targets == new_targets
    assert len(new_targets) == 9

    print("TEST 1 PASSED")

    print("\nTEST 2: UNIQUE DRONE ASSIGNMENTS")

    assert len({
        a["drone_id"]
        for a in result["assignments"]
    }) == 9

    assert len(result["standby_drones"]) == 1

    print("TEST 2 PASSED")

    print("\nTEST 3: FORMATION ENDPOINT CONSISTENCY")

    positions = {
        p["drone_id"]: p
        for p in result["positions"]
    }

    for a in result["assignments"]:

        p = positions[a["drone_id"]]

        assert tuple(a["path"][0]) == (
            p["row"], p["col"]
        )

    print("TEST 3 PASSED")

    print("\nTEST 4: GRID CLEARANCE")

    assert all(
        safe[r, c]
        for a in result["assignments"]
        for r, c in a["path"]
    )

    print("TEST 4 PASSED")

    print("\nTEST 5: TRAJECTORY REVALIDATION")

    paths = {
        a["drone_id"]: a["path"]
        for a in result["assignments"]
    }

    for d in result["standby_drones"]:

        p = positions[d]

        paths[d] = [
            (p["row"], p["col"])
        ]

    trajectories = {
        d: scheduler.apply_delay(
            detector.build_trajectory(path, grid),
            result["delays"][d]
        )
        for d, path in paths.items()
    }

    pairs = detector.detect(trajectories)

    conflicts = [
        p for p in pairs
        if p["conflict"]
    ]

    minimum = min(
        p["minimum_distance_m"]
        for p in pairs
    )

    assert len(trajectories) == 10
    assert len(pairs) == 45
    assert not conflicts
    assert minimum >= 5-1e-9

    print("TEST 5 PASSED")

    print("\nTEST 6: SEPARATION PRESERVATION")

    previous = selected["schedule"][
        "minimum_separation_m"
    ]

    assert abs(minimum-previous) < 1e-6

    print("TEST 6 PASSED")

    print("\nUPDATED EXPLORATION ASSIGNMENTS")

    for a in sorted(
        result["assignments"],
        key=lambda x: x["drone_id"]
    ):

        print(
            f"D{a['drone_id']:02d} | "
            f"Slot {a['formation_slot']:02d} | "
            f"Target T{a['target_id']:02d} | "
            f"Distance: {a['path_distance_m']:.2f} m"
        )

    print("\nFINAL RESULTS")

    print("Active drones:", len(result["assignments"]))
    print("Standby drones:", result["standby_drones"])
    print("Validated pairs:", len(pairs))
    print("Remaining conflicts:", len(conflicts))
    print("Minimum separation:", round(minimum, 3), "m")

    result["pair_results"] = pairs
    result["minimum_separation_m"] = minimum
    result["remaining_conflicts"] = len(conflicts)
    result["status"] = "EXPLORATION_PLAN_VERIFIED"

    Path(
        "data/reassigned_exploration_plan.json"
    ).write_text(
        json.dumps(result, indent=2)
    )

    print("\nEXPLORATION ROUTE REASSIGNMENT VERIFIED")
    print("NO FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
