import json
import math
import numpy as np

from pathlib import Path
from itertools import combinations

from backend.app.exploration.geofence_target_generator import GeofenceTargetGenerator
from backend.app.exploration.target_allocator import TargetAllocator
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    generator = GeofenceTargetGenerator()
    allocator = TargetAllocator()

    print("="*60)
    print("SWARMSIM AI - GEOFENCE AWARE EXPLORATION")
    print("="*60)

    print("\nTEST 1: GEOFENCE BOUNDARIES")

    assert generator.is_inside(0, 0)
    assert generator.is_inside(-20, 0)
    assert generator.is_inside(100, 150)

    assert not generator.is_inside(0, -1)
    assert not generator.is_inside(-21, 10)
    assert not generator.is_inside(101, 10)
    assert not generator.is_inside(0, 151)

    print("TEST 1 PASSED")

    print("\nTEST 2: EMPTY INPUT")

    result = generator.generate([], grid)

    assert result["generated_targets"] == 0

    print("TEST 2 PASSED")

    print("\nTEST 3: LIVE FRONTIER FILTERING")

    clusters = json.loads(
        Path("data/frontier_clusters.json").read_text()
    )

    result = generator.generate(
        clusters, grid, max_targets=10
    )

    targets = result["targets"]

    assert len(targets) > 0
    assert len(targets) <= 10

    print(
        "Accepted frontier cells:",
        result["accepted_frontier_cells"]
    )

    print(
        "Rejected frontier cells:",
        result["rejected_frontier_cells"]
    )

    print("Generated targets:", len(targets))

    print("TEST 3 PASSED")

    print("\nTEST 4: TARGET VALIDITY")

    frontier = np.load("data/frontier_map.npy")

    for t in targets:

        assert generator.is_inside(
            t["north"], t["east"]
        )

        assert frontier[t["row"], t["col"]]

    print("All targets inside geofence")
    print("All targets belong to frontier cells")

    print("TEST 4 PASSED")

    print("\nTEST 5: TARGET SEPARATION")

    distances = []

    for a, b in combinations(targets, 2):

        distance = math.hypot(
            a["north"]-b["north"],
            a["east"]-b["east"]
        )

        assert distance >= 8.0

        distances.append(distance)

    if distances:

        print(
            "Minimum separation:",
            round(min(distances), 2),
            "m"
        )

    print("TEST 5 PASSED")

    print("\nTEST 6: INTEGRATED SWARM ALLOCATION")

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

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    allocation = allocator.allocate(
        drones, targets, probabilities, grid
    )

    assignments = allocation["assignments"]

    assert len(assignments) == len(targets)

    assert len({
        a["drone_id"] for a in assignments
    }) == len(assignments)

    assert len({
        a["target_id"] for a in assignments
    }) == len(assignments)

    print("Assigned drones:", len(assignments))
    print("Standby:", allocation["standby_drones"])

    for a in assignments:

        print(
            f"D{a['drone_id']:02d} -> "
            f"T{a['target_id']:02d} | "
            f"N: {a['north']:.2f} | "
            f"E: {a['east']:.2f} | "
            f"Utility: {a['utility']:.4f}"
        )

    Path(
        "data/geofence_exploration_targets.json"
    ).write_text(
        json.dumps(result, indent=2)
    )

    Path(
        "data/geofence_exploration_assignments.json"
    ).write_text(
        json.dumps(allocation, indent=2)
    )

    print("TEST 6 PASSED")

    print("\nALL GEOFENCE EXPLORATION TESTS PASSED")


if __name__ == "__main__":
    main()
