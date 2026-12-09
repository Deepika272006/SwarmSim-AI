import json
import math
import numpy as np

from pathlib import Path
from itertools import combinations

from backend.app.exploration.target_generator import TargetGenerator
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    generator = TargetGenerator(min_spacing=8.0)

    print("=" * 60)
    print("SWARMSIM AI - MULTI-TARGET GENERATION")
    print("=" * 60)

    print("\nTEST 1: EMPTY CLUSTERS")

    assert generator.generate([], grid) == []

    print("TEST 1 PASSED")

    print("\nTEST 2: SMALL FRONTIER")

    small = [{
        "cluster_id": 1,
        "cells": [(10, 10), (10, 11), (10, 12)]
    }]

    targets = generator.generate(small, grid)

    assert len(targets) == 1

    print("TEST 2 PASSED")

    print("\nTEST 3: TARGET LIMIT")

    large = [{
        "cluster_id": 1,
        "cells": [(50, c) for c in range(100)]
    }]

    targets = generator.generate(
        large, grid, max_targets=5
    )

    assert len(targets) == 5

    print("TEST 3 PASSED")

    print("\nTEST 4: LIVE MAP TARGET GENERATION")

    clusters = json.loads(
        Path("data/frontier_clusters.json").read_text()
    )

    frontier = np.load("data/frontier_map.npy")

    targets = generator.generate(
        clusters, grid, max_targets=10
    )

    assert 0 < len(targets) <= 10

    print("Generated targets:", len(targets))

    print("TEST 4 PASSED")

    print("\nTEST 5: FRONTIER VALIDITY")

    for target in targets:

        assert frontier[
            target["row"], target["col"]
        ]

    print("All targets belong to frontier cells")
    print("TEST 5 PASSED")

    print("\nTEST 6: SPATIAL SEPARATION")

    distances = []

    for a, b in combinations(targets, 2):

        distance = math.hypot(
            a["north"]-b["north"],
            a["east"]-b["east"]
        )

        assert distance >= generator.min_spacing

        distances.append(distance)

    if distances:
        print(
            "Minimum target separation:",
            round(min(distances), 2),
            "m"
        )

    print("TEST 6 PASSED")

    print("\nGENERATED EXPLORATION TARGETS")

    for target in targets:

        print(
            f"Target {target['target_id']:02d} | "
            f"North: {target['north']:.2f} m | "
            f"East: {target['east']:.2f} m"
        )

    Path("data/exploration_targets.json").write_text(
        json.dumps(targets, indent=2)
    )

    print("\nALL TARGET GENERATION TESTS PASSED")


if __name__ == "__main__":
    main()
