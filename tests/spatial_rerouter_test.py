import json
import numpy as np

from pathlib import Path

from backend.app.exploration.spatial_rerouter import SpatialRerouter
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    rerouter = SpatialRerouter()

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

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

    schedule = json.loads(
        Path(
            "data/cooperative_swarm_schedule.json"
        ).read_text()
    )

    paths = {
        a["drone_id"]: a["path"]
        for a in allocation["assignments"]
    }

    for p in formation["positions"]:

        d = p["drone_id"]

        if d not in paths:

            paths[d] = [
                [p["row"], p["col"]]
            ]

    delays = {
        int(d): delay
        for d, delay in schedule["delays"].items()
    }

    print("="*60)
    print("SWARMSIM AI - ADAPTIVE SPATIAL REROUTING")
    print("="*60)

    print("\nSearching alternative routes...")

    result = rerouter.resolve(
        paths, delays, safe, grid
    )

    print("\nTEST 1: CONFLICT REDUCTION")

    assert result["remaining_conflicts"] <= (
        result["initial_conflicts"]
    )

    print("Initial:", result["initial_conflicts"])
    print("Remaining:", result["remaining_conflicts"])
    print("TEST 1 PASSED")

    print("\nTEST 2: ENDPOINT PRESERVATION")

    for d, path in result["paths"].items():

        assert tuple(path[0]) == tuple(paths[d][0])

        assert tuple(path[-1]) == tuple(paths[d][-1])

    print("TEST 2 PASSED")

    print("\nTEST 3: OBSTACLE CLEARANCE")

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

    print("TEST 5 PASSED")

    print("\nREROUTING EVENTS")

    for event in result["rerouting_events"]:

        print(
            f"D{event['drone_id']:02d} | "
            f"Old distance: "
            f"{event['old_distance_m']:.2f} m | "
            f"New distance: "
            f"{event['new_distance_m']:.2f} m"
        )

    print("\nFINAL RESULTS")

    print(
        "Alternative routes evaluated:",
        result["evaluated_alternatives"]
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

    Path("data/spatial_rerouting_report.json").write_text(
        json.dumps(result, indent=2)
    )

    if result["status"] == "REROUTING_APPROVED":

        assert result["remaining_conflicts"] == 0

        assert result["minimum_separation_m"] >= 5-1e-9

        print("\nSPATIAL REROUTING VERIFIED")

    else:

        print("\nCONFLICTS REMAIN - DO NOT EXECUTE")

    print("\nALL SPATIAL DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
