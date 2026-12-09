import json
import numpy as np
from pathlib import Path

from backend.app.exploration.astar_planner import AStarPlanner
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    planner = AStarPlanner()

    print("="*60)
    print("SWARMSIM AI - A STAR PATH PLANNING")
    print("="*60)

    print("\nTEST 1: DIRECT FREE PATH")

    p = np.full((200, 200), 0.2)

    result = planner.plan(
        p, grid, (50, 50), (60, 50)
    )

    assert result["status"] == "PATH_FOUND"
    assert np.isclose(result["distance_m"], 10)

    print("Path distance:", result["distance_m"])
    print("TEST 1 PASSED")

    print("\nTEST 2: OBSTACLE DETOUR")

    p[55, 50:65] = 0.95

    result = planner.plan(
        p, grid, (50, 55), (60, 55)
    )

    assert result["status"] == "PATH_FOUND"
    assert result["distance_m"] > 10

    assert all(
        p[r, c] <= 0.3
        for r, c in result["path"]
    )

    print("Detour distance:", result["distance_m"])
    print("TEST 2 PASSED")

    print("\nTEST 3: UNKNOWN CELL REJECTION")

    p = np.full((200, 200), 0.5)
    p[50, 50] = 0.2
    p[60, 60] = 0.2

    result = planner.plan(
        p, grid, (50, 50), (60, 60)
    )

    assert result["status"] == "NO_PATH"

    print("TEST 3 PASSED")

    print("\nTEST 4: GEOFENCE REJECTION")

    p = np.full((200, 200), 0.2)

    result = planner.plan(
        p, grid, (50, 50), (50, 40)
    )

    assert result["status"] == "INVALID_ENDPOINT"

    print("TEST 4 PASSED")

    print("\nTEST 5: DIAGONAL CORNER SAFETY")

    p = np.full((200, 200), 0.95)
    p[50, 50] = 0.2
    p[51, 51] = 0.2

    result = planner.plan(
        p, grid, (50, 50), (51, 51)
    )

    assert result["status"] == "NO_PATH"

    print("TEST 5 PASSED")

    print("\nTEST 6: SAVED LIVE MAP ROUTES")

    p = np.load(
        "data/continuous_occupancy_map.npy"
    )

    allocation = json.loads(
        Path(
            "data/geofence_exploration_assignments.json"
        ).read_text()
    )

    positions = [
        (0, 0), (3, 0), (6, 0),
        (0, 3), (3, 3), (6, 3),
        (9, 0), (9, 3), (12, 0),
        (12, 3)
    ]

    routes = []

    for a in allocation["assignments"]:

        drone_id = a["drone_id"]

        n, e = positions[drone_id-1]

        start = grid.world_to_grid(n, e)
        goal = (a["row"], a["col"])

        result = planner.plan(
            p, grid, start, goal
        )

        if result["status"] == "PATH_FOUND":

            allowed = planner.traversable_map(
                p, grid
            )

            assert all(
                allowed[r, c]
                for r, c in result["path"]
            )

            assert result["path"][0] == start
            assert result["path"][-1] == goal

        routes.append({
            "drone_id": drone_id,
            "target_id": a["target_id"],
            **result
        })

        print(
            f"D{drone_id:02d} -> "
            f"T{a['target_id']:02d} | "
            f"{result['status']} | "
            f"Distance: {result['distance_m']}"
        )

    found = sum(
        r["status"] == "PATH_FOUND"
        for r in routes
    )

    print("\nRoutes found:", found)
    print("Routes unavailable:", len(routes)-found)

    Path("data/exploration_routes.json").write_text(
        json.dumps(routes, indent=2)
    )

    print("TEST 6 COMPLETED")
    print("\nALL A STAR PLANNER TESTS COMPLETED")


if __name__ == "__main__":
    main()
