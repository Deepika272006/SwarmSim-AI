import json
import math
import numpy as np

from pathlib import Path
from itertools import combinations

from backend.app.exploration.formation_planner import FormationPlanner
from backend.app.exploration.safe_route_planner import SafeRoutePlanner
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    planner = FormationPlanner(5.0)

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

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
    print("SWARMSIM AI - SAFE SWARM FORMATION")
    print("="*60)

    print("\nTEST 1: EMPTY SAFE MAP")

    empty = np.zeros_like(safe, dtype=bool)

    result = planner.plan(drones, empty, grid)

    assert result["total_positions"] == 0

    print("TEST 1 PASSED")

    print("\nTEST 2: FORMATION GENERATION")

    result = planner.plan(drones, safe, grid)

    positions = result["positions"]

    assert len(positions) == 10

    print("Generated positions:", len(positions))
    print("TEST 2 PASSED")

    print("\nTEST 3: CLEARANCE VALIDATION")

    assert all(
        safe[p["row"], p["col"]]
        for p in positions
    )

    print("All positions satisfy clearance")
    print("TEST 3 PASSED")

    print("\nTEST 4: INTER-DRONE SEPARATION")

    distances = []

    for a, b in combinations(positions, 2):

        distance = math.hypot(
            a["north"]-b["north"],
            a["east"]-b["east"]
        )

        assert distance >= 5.0

        distances.append(distance)

    print(
        "Minimum separation:",
        round(min(distances), 2),
        "m"
    )

    print("TEST 4 PASSED")

    print("\nTEST 5: UNIQUE FORMATION POSITIONS")

    assert len({
        (p["row"], p["col"])
        for p in positions
    }) == 10

    print("TEST 5 PASSED")

    print("\nTEST 6: INTEGRATED ROUTE PLANNING")

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    targets = json.loads(
        Path(
            "data/safe_observation_targets.json"
        ).read_text()
    )["targets"]

    simulated_drones = [
        {
            **p,
            "battery": 100.0,
            "available": True,
            "telemetry_fresh": True
        }
        for p in positions
    ]

    route_planner = SafeRoutePlanner()

    allocation = route_planner.allocate(
        simulated_drones,
        targets,
        probabilities,
        grid
    )

    assert len(
        allocation["blocked_start_drones"]
    ) == 0

    assignments = allocation["assignments"]

    assert len(assignments) == 9

    assert all(
        safe[r, c]
        for a in assignments
        for r, c in a["path"]
    )

    print(
        "Blocked starting positions:",
        allocation["blocked_start_drones"]
    )

    print("Assigned drones:", len(assignments))
    print("Standby:", allocation["standby_drones"])

    print("TEST 6 PASSED")

    print("\nPROPOSED SAFE FORMATION")

    for p in positions:

        print(
            f"D{p['drone_id']:02d} | "
            f"North: {p['north']:.2f} | "
            f"East: {p['east']:.2f} | "
            f"Shift: {p['displacement_m']:.2f} m"
        )

    print("\nPROPOSED EXPLORATION ROUTES")

    for a in assignments:

        print(
            f"D{a['drone_id']:02d} -> "
            f"T{a['target_id']:02d} | "
            f"Distance: "
            f"{a['path_distance_m']:.2f} m"
        )

    Path("data/safe_swarm_formation.json").write_text(
        json.dumps(result, indent=2)
    )

    Path("data/formation_exploration_routes.json").write_text(
        json.dumps(allocation, indent=2)
    )

    print("\nALL SAFE FORMATION TESTS PASSED")


if __name__ == "__main__":
    main()
