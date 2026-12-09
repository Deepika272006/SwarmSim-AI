import json
import numpy as np

from pathlib import Path

from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.exploration.formation_planner import FormationPlanner
from backend.app.exploration.safe_route_planner import SafeRoutePlanner
from backend.app.exploration.trajectory_detector import TrajectoryDetector
from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler


def main():

    grid = OccupancyGrid()
    allocator = SafeRoutePlanner()
    detector = TrajectoryDetector()
    scheduler = TrajectoryScheduler()

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    targets = json.loads(
        Path(
            "data/safe_observation_targets.json"
        ).read_text()
    )["targets"]

    original_positions = [
        (0, 0), (3, 0), (6, 0),
        (0, 3), (3, 3), (6, 3),
        (9, 0), (9, 3), (12, 0),
        (12, 3)
    ]

    drones = [
        {
            "drone_id": i+1,
            "north": n,
            "east": e
        }
        for i, (n, e) in enumerate(
            original_positions
        )
    ]

    print("="*60)
    print("SWARMSIM AI - ADAPTIVE FORMATION")
    print("="*60)

    results = []
    approved = []

    for spacing in [5, 6, 7, 8, 9, 10]:

        print(f"\nTESTING {spacing} m FORMATION")

        planner = FormationPlanner(spacing)

        formation = planner.plan(
            drones, safe, grid
        )

        positions = formation["positions"]

        print("Formation positions:", len(positions))

        if len(positions) != 10:

            print("Incomplete formation - rejected")
            continue

        simulated_drones = [
            {
                **p,
                "battery": 100.0,
                "available": True,
                "telemetry_fresh": True
            }
            for p in positions
        ]

        allocation = allocator.allocate(
            simulated_drones,
            targets,
            probabilities,
            grid
        )

        trajectories = {
            a["drone_id"]: detector.build_trajectory(
                a["path"], grid
            )
            for a in allocation["assignments"]
        }

        for p in positions:

            d = p["drone_id"]

            if d not in trajectories:

                trajectories[d] = (
                    detector.build_trajectory(
                        [(p["row"], p["col"])],
                        grid
                    )
                )

        pairs = detector.detect(trajectories)

        conflicts = [
            p for p in pairs
            if p["conflict"]
        ]

        minimum = min(
            p["minimum_distance_m"]
            for p in pairs
        )

        assigned = len(
            allocation["assignments"]
        )

        total_shift = sum(
            p["displacement_m"]
            for p in positions
        )

        print("Assigned drones:", assigned)
        print("Conflicting pairs:", len(conflicts))
        print("Minimum separation:", round(minimum, 3))
        print("Total formation shift:", round(total_shift, 2))

        result = {
            "formation_spacing_m": spacing,
            "assigned_drones": assigned,
            "initial_conflicts": len(conflicts),
            "minimum_separation_m": minimum,
            "total_shift_m": total_shift,
            "formation": formation,
            "allocation": allocation
        }

        results.append(result)

        if assigned != len(targets):

            print("Incomplete target allocation")
            continue

        if allocation["blocked_start_drones"]:

            print("Blocked starting positions")
            continue

        if conflicts:

            print("Attempting departure scheduling...")

            schedule = scheduler.schedule(
                trajectories
            )

        else:

            schedule = scheduler.schedule(
                trajectories
            )

        result["schedule"] = schedule

        print(
            "Remaining conflicts:",
            schedule["remaining_conflicts"]
        )

        print(
            "Final separation:",
            round(
                schedule["minimum_separation_m"], 3
            )
        )

        print("Status:", schedule["status"])

        if schedule["status"] == "SCHEDULE_APPROVED":

            approved.append(result)

    print("\n" + "="*60)
    print("FORMATION COMPARISON")
    print("="*60)

    for r in results:

        schedule = r.get("schedule", {})

        print(
            f"Spacing: {r['formation_spacing_m']} m | "
            f"Assigned: {r['assigned_drones']} | "
            f"Initial conflicts: {r['initial_conflicts']} | "
            f"Remaining: "
            f"{schedule.get('remaining_conflicts', 'N/A')}"
        )

    report = {
        "results": results,
        "approved_formations": len(approved)
    }

    if approved:

        best = min(
            approved,
            key=lambda r: (
                r["total_shift_m"],
                r["schedule"]["mission_duration_s"]
            )
        )

        report["status"] = "FORMATION_PLAN_APPROVED"
        report["best_formation"] = best

        print("\nBEST FORMATION")

        print(
            "Spacing:",
            best["formation_spacing_m"], "m"
        )

        print(
            "Assigned drones:",
            best["assigned_drones"]
        )

        print(
            "Remaining conflicts:",
            best["schedule"]["remaining_conflicts"]
        )

        print(
            "Minimum separation:",
            best["schedule"]["minimum_separation_m"]
        )

        print("\nADAPTIVE FORMATION PLAN VERIFIED")

    else:

        report["status"] = "NO_APPROVED_FORMATION"

        print("\nNO APPROVED FORMATION")
        print("DO NOT EXECUTE FLIGHT")

    Path("data/adaptive_formation_report.json").write_text(
        json.dumps(report, indent=2)
    )

    print("\nALL FORMATION DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
