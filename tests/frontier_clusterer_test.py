import json
import numpy as np
from pathlib import Path

from backend.app.exploration.frontier_clusterer import FrontierClusterer
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    clusterer = FrontierClusterer()

    print("=" * 60)
    print("SWARMSIM AI - FRONTIER CLUSTERING")
    print("=" * 60)

    print("\nTEST 1: EMPTY FRONTIER MAP")

    frontier = np.zeros((20, 20), dtype=bool)

    assert len(clusterer.cluster(frontier, grid)) == 0

    print("TEST 1 PASSED")

    print("\nTEST 2: SEPARATE CLUSTERS")

    frontier[2, 2:7] = True
    frontier[10, 10:15] = True

    clusters = clusterer.cluster(frontier, grid)

    assert len(clusters) == 2
    assert all(c["size"] == 5 for c in clusters)

    print("Detected clusters:", len(clusters))
    print("TEST 2 PASSED")

    print("\nTEST 3: SMALL CLUSTER REJECTION")

    frontier[18, 18] = True

    clusters = clusterer.cluster(frontier, grid)

    assert len(clusters) == 2

    print("Isolated frontier rejected")
    print("TEST 3 PASSED")

    print("\nTEST 4: VALID TARGET SELECTION")

    for cluster in clusters:

        r = cluster["target_row"]
        c = cluster["target_col"]

        assert frontier[r, c]

    print("All targets belong to frontier cells")
    print("TEST 4 PASSED")

    print("\nTEST 5: DIAGONAL CONNECTIVITY")

    diagonal = np.zeros((10, 10), dtype=bool)

    diagonal[2, 2] = True
    diagonal[3, 3] = True
    diagonal[4, 4] = True

    result = clusterer.cluster(diagonal, grid)

    assert len(result) == 1
    assert result[0]["size"] == 3

    print("Diagonal neighbors grouped correctly")
    print("TEST 5 PASSED")

    print("\nTEST 6: LIVE MAP CLUSTERING")

    frontier = np.load("data/frontier_map.npy")

    clusters = clusterer.cluster(frontier, grid)

    assert len(clusters) > 0

    total = int(frontier.sum())
    retained = sum(c["size"] for c in clusters)

    assert retained <= total

    for cluster in clusters:

        assert frontier[
            cluster["target_row"],
            cluster["target_col"]
        ]

    print("Total frontier cells:", total)
    print("Exploration clusters:", len(clusters))
    print("Retained cells:", retained)
    print("Rejected cells:", total - retained)

    reduction = 100*(1-len(clusters)/total)

    print(f"Candidate reduction: {reduction:.2f}%")

    print("\nEXPLORATION TARGETS")

    for cluster in clusters:

        print(
            f"Cluster {cluster['cluster_id']:02d} | "
            f"Size: {cluster['size']} | "
            f"North: {cluster['north']:.2f} m | "
            f"East: {cluster['east']:.2f} m"
        )

    Path("data/frontier_clusters.json").write_text(
        json.dumps(clusters, indent=2)
    )

    print("TEST 6 PASSED")

    print("\nALL FRONTIER CLUSTERING TESTS PASSED")


if __name__ == "__main__":
    main()
