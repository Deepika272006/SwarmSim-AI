import json
import numpy as np

from pathlib import Path

from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    scheduler = TrajectoryScheduler()
    detector = scheduler.detector

    print("="*60)
    print("SWARMSIM AI - TRAJECTORY SCHEDULING")
    print("="*60)

    print("\nTEST 1: SAFE TRAJECTORIES")

    a = detector.build_trajectory(
        [(50, 50), (60, 50)], grid
    )

    b = detector.build_trajectory(
        [(50, 56), (60, 56)], grid
    )

    result = scheduler.schedule({
        1: a,
        2: b
    })

    assert result["status"] == "SCHEDULE_APPROVED"

    assert all(
        d == 0
        for d in result["delays"].values()
    )

    print("TEST 1 PASSED")

    print("\nTEST 2: CROSSING CONFLICT RESOLUTION")

    a = detector.build_trajectory(
        [(50, 60), (70, 60)], grid
    )

    b = detector.build_trajectory(
        [(60, 50), (60, 70)], grid
    )

    result = scheduler.schedule({
        1: a,
        2: b
    })

    assert result["initial_conflicts"] == 1

    assert result["remaining_conflicts"] == 0

    assert result["minimum_separation_m"] >= 5-1e-9

    print("Resolved delays:", result["delays"])
    print("TEST 2 PASSED")

    print("\nTEST 3: STATIONARY OBSTRUCTION")

    b = detector.build_trajectory(
        [(60, 60)], grid
    )

    result = scheduler.schedule({
        1: a,
        2: b
    })

    assert result["status"] == "UNRESOLVED_CONFLICTS"

    print("Unresolvable conflict correctly rejected")
    print("TEST 3 PASSED")

    print("\nTEST 4: DEPARTURE DELAY VALIDATION")

    delayed = scheduler.apply_delay(a, 3.0)

    assert np.allclose(
        detector.position_at(delayed, 2.0),
        a["points"][0]
    )

    assert np.isclose(
        delayed["duration"],
        a["duration"]+3
    )

    print("TEST 4 PASSED")

    print("\nTEST 5: TEN-DRONE SWARM SCHEDULING")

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

    print("Calculating coordinated schedule...")
    print("Please wait.")

    result = scheduler.schedule(trajectories)

    assert len(result["pair_results"]) == 45

    assert all(
        0 <= d <= 30
        for d in result["delays"].values()
    )

    print("\nFINAL SWARM SCHEDULE")

    for drone_id, delay in sorted(
        result["delays"].items()
    ):

        print(
            f"D{drone_id:02d} | "
            f"Departure delay: {delay:.2f} s"
        )

    print(
        "\nInitial conflicts:",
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

    print(
        "Estimated mission duration:",
        round(result["mission_duration_s"], 2),
        "s"
    )

    print("Iterations:", result["iterations"])
    print("Schedule status:", result["status"])

    Path("data/coordinated_swarm_schedule.json").write_text(
        json.dumps(result, indent=2)
    )

    if result["status"] == "SCHEDULE_APPROVED":

        assert result["remaining_conflicts"] == 0

        assert result["minimum_separation_m"] >= 5-1e-9

        print("\nSWARM SCHEDULE VERIFIED")

    else:

        print("\nSCHEDULE REJECTED - DO NOT EXECUTE")

    print("\nALL SCHEDULING DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
