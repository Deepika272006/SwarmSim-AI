import numpy as np

from backend.app.exploration.frontier_detector import FrontierDetector
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    detector = FrontierDetector()
    grid = OccupancyGrid()

    print("=" * 60)
    print("SWARMSIM AI - FRONTIER DETECTION")
    print("=" * 60)

    print("\nTEST 1: UNKNOWN ENVIRONMENT")

    p = np.full((10, 10), 0.5)

    assert detector.detect(p).sum() == 0

    print("No known free space")
    print("TEST 1 PASSED")

    print("\nTEST 2: KNOWN FREE REGION")

    p[3:7, 3:7] = 0.2

    frontier = detector.detect(p)

    assert frontier.sum() == 12

    print("Frontier cells:", frontier.sum())
    print("TEST 2 PASSED")

    print("\nTEST 3: OBSTACLE REJECTION")

    p[3, 3] = 0.9

    frontier = detector.detect(p)

    assert not frontier[3, 3]

    print("Occupied cell rejected")
    print("TEST 3 PASSED")

    print("\nTEST 4: FULLY EXPLORED MAP")

    p = np.full((10, 10), 0.2)

    assert detector.detect(p).sum() == 0

    print("No remaining frontiers")
    print("TEST 4 PASSED")

    print("\nTEST 5: LIVE PX4 MAP")

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    frontier = detector.detect(probabilities)

    assert frontier.sum() > 0

    assert np.all(
        probabilities[frontier] <= 0.3
    )

    candidates = detector.get_candidates(
        probabilities, grid
    )

    assert len(candidates) == frontier.sum()

    print("Map shape:", probabilities.shape)
    print("Frontier cells:", frontier.sum())
    print("Exploration candidates:", len(candidates))

    print("\nFIRST FIVE CANDIDATES")

    for candidate in candidates[:5]:
        print(candidate)

    np.save(
        "data/frontier_map.npy",
        frontier
    )

    print("TEST 5 PASSED")

    print("\nALL FRONTIER DETECTION TESTS PASSED")


if __name__ == "__main__":
    main()
