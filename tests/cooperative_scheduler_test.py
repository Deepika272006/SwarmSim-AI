import json
from pathlib import Path

from backend.app.exploration.cooperative_scheduler import CooperativeScheduler
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()

    scheduler = CooperativeScheduler(
        speed=2.0,
        min_separation=5.0,
        delay_step=0.5,
        max_delay=30.0
    )

    detector = scheduler.detector

    print("="*60)
    print("SWARMSIM AI - COOPERATIVE SCHEDULING")
    print("="*60)

    print("\nTEST 1: SAFE PARALLEL ROUTES")

    a = detector.build_trajectory(
        [(50, 50), (60, 50)], grid
    )

    b = detector.build_trajectory(
        [(50, 56), (60, 56)], grid
    )

    result = scheduler.schedule({1: a, 2: b})

    assert result["status"] == "SCHEDULE_APPROVED"

    assert result["remaining_conflicts"] == 0

    print("TEST 1 PASSED")

    print("\nTEST 2: CROSSING ROUTES")

    a = detector.build_trajectory(
        [(50, 60), (70, 60)], grid
    )

    b = detector.build_trajectory(
        [(60, 50), (60, 70)], grid
    )

    result = scheduler.schedule({1: a, 2: b})

    assert result["remaining_conflicts"] == 0

    print("TEST 2 PASSED")

    print("\nTEST 3: IMPOSSIBLE STATIONARY CONFLICT")

    b = detector.build_trajectory(
        [(60, 60)], grid
    )

    result = scheduler.schedule({1: a, 2: b})

    assert result["status"] == (
        "SPATIAL_REROUTING_REQUIRED"
    )

    print("TEST 3 PASSED")

    print("\nTEST 4: TEN-DRONE COOPERATIVE SCHEDULING")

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

    print("Searching cooperative departure delays...")
    print("This calculation may take some time.")

    result = scheduler.schedule(trajectories)

    assert len(result["pair_results"]) == 45

    assert result["remaining_conflicts"] <= (
        result["greedy_remaining_conflicts"]
    )

    print("\nFINAL DEPARTURE SCHEDULE")

    for drone_id, delay in sorted(
        result["delays"].items()
    ):

        print(
            f"D{drone_id:02d} | "
            f"Delay: {delay:.2f} s"
        )

    print(
        "\nInitial conflicts:",
        result["initial_conflicts"]
    )

    print(
        "After greedy scheduling:",
        result["greedy_remaining_conflicts"]
    )

    print(
        "After cooperative scheduling:",
        result["remaining_conflicts"]
    )

    print(
        "Minimum separation:",
        round(result["minimum_separation_m"], 3),
        "m"
    )

    print(
        "Joint iterations:",
        result["joint_iterations"]
    )

    print("Status:", result["status"])

    print("\nREMAINING CONFLICT DETAILS")

    for c in result["conflicts"]:

        print(
            f"D{c['drone_1']:02d} vs "
            f"D{c['drone_2']:02d} | "
            f"Distance: "
            f"{c['minimum_distance_m']:.3f} m | "
            f"Time: {c['closest_time_s']:.3f} s"
        )

    Path("data/cooperative_swarm_schedule.json").write_text(
        json.dumps(result, indent=2)
    )

    if result["status"] == "SCHEDULE_APPROVED":

        assert result["minimum_separation_m"] >= 5-1e-9

        print("\nCOOPERATIVE SCHEDULE VERIFIED")

    else:

        print("\nSPATIAL REROUTING REQUIRED")
        print("DO NOT EXECUTE FLIGHT")

    print("\nALL COOPERATIVE DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
