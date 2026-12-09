import json
import numpy as np

from pathlib import Path

from backend.app.exploration.space_time_astar import SpaceTimeAStar
from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()

    planner = SpaceTimeAStar()
    scheduler = TrajectoryScheduler()
    detector = scheduler.detector

    print("="*60)
    print("SWARMSIM AI - SPACE-TIME A*")
    print("="*60)

    print("\nTEST 1: UNOBSTRUCTED ROUTE")

    safe = np.ones((200, 200), dtype=bool)

    result = planner.plan(
        (50, 50),
        (60, 50),
        safe, grid, {}
    )

    assert result["status"] == "PATH_FOUND"

    assert result["waiting_steps"] == 0

    print("TEST 1 PASSED")

    print("\nTEST 2: STATIONARY RESERVATION")

    stationary = detector.build_trajectory(
        [(55, 50)], grid
    )

    result = planner.plan(
        (50, 50),
        (60, 50),
        safe, grid,
        {2: stationary}
    )

    assert result["status"] == "PATH_FOUND"

    check = detector.compare(
        result["trajectory"],
        stationary
    )

    assert not check["conflict"]

    print(
        "Minimum separation:",
        check["minimum_distance_m"]
    )

    print("TEST 2 PASSED")

    print("\nTEST 3: INVALID ENDPOINT")

    safe[50, 50] = False

    result = planner.plan(
        (50, 50),
        (60, 50),
        safe, grid, {}
    )

    assert result["status"] == "INVALID_ENDPOINT"

    print("TEST 3 PASSED")

    print("\nTEST 4: TEN-DRONE INTEGRATION")

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

    previous = json.loads(
        Path(
            "data/joint_optimization_report.json"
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

    trajectories = {
        d: scheduler.apply_delay(
            detector.build_trajectory(path, grid),
            delays[d]
        )
        for d, path in paths.items()
    }

    approved = None

    for drone_id in [1, 2]:

        print(f"\nReplanning D{drone_id:02d}...")

        reservations = {
            d: trajectory
            for d, trajectory in trajectories.items()
            if d != drone_id
        }

        result = planner.plan(
            paths[drone_id][0],
            paths[drone_id][-1],
            safe,
            grid,
            reservations
        )

        print("Status:", result["status"])

        print(
            "Expanded states:",
            result.get("expanded_states", 0)
        )

        if result["status"] != "PATH_FOUND":
            continue

        trial = trajectories.copy()

        trial[drone_id] = result["trajectory"]

        pairs = detector.detect(trial)

        conflicts = [
            p for p in pairs
            if p["conflict"]
        ]

        minimum = min(
            p["minimum_distance_m"]
            for p in pairs
        )

        print(
            "Waiting steps:",
            result["waiting_steps"]
        )

        print("Conflicting pairs:", len(conflicts))

        print(
            "Minimum separation:",
            round(minimum, 3), "m"
        )

        if conflicts:
            continue

        assert len(pairs) == 45

        assert all(
            safe[r, c]
            for r, c in result["path"]
        )

        approved = {
            "status": "SPACE_TIME_PLAN_APPROVED",
            "replanned_drone": drone_id,
            "path": result["path"],
            "waiting_steps": result["waiting_steps"],
            "minimum_separation_m": minimum,
            "remaining_conflicts": 0,
            "pair_results": pairs,
            "trajectories": {
                d: {
                    "points": t["points"].tolist(),
                    "times": t["times"].tolist(),
                    "duration": t["duration"]
                }
                for d, t in trial.items()
            }
        }

        break

    if approved is None:

        approved = {
            "status": "NO_APPROVED_PLAN"
        }

        print("\nNO APPROVED PLAN - DO NOT EXECUTE")

    else:

        print("\nSPACE-TIME SWARM PLAN VERIFIED")

    Path("data/space_time_report.json").write_text(
        json.dumps(approved, indent=2)
    )

    print("\nALL SPACE-TIME DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
