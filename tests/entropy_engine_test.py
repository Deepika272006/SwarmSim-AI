import numpy as np

from backend.app.exploration.entropy_engine import EntropyEngine
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    engine = EntropyEngine()
    grid = OccupancyGrid()

    print("=" * 60)
    print("SWARMSIM AI - UNCERTAINTY ANALYSIS")
    print("=" * 60)

    print("\nTEST 1: UNKNOWN CELL")

    h = engine.calculate_entropy(0.5)

    assert np.isclose(h, 1.0)

    print("Entropy:", float(h))
    print("TEST 1 PASSED")

    print("\nTEST 2: CERTAIN CELLS")

    assert engine.calculate_entropy(0.0) == 0
    assert engine.calculate_entropy(1.0) == 0

    print("Certain cells have zero entropy")
    print("TEST 2 PASSED")

    print("\nTEST 3: ENTROPY SYMMETRY")

    assert np.isclose(
        engine.calculate_entropy(0.2),
        engine.calculate_entropy(0.8)
    )

    print("TEST 3 PASSED")

    print("\nTEST 4: SENSOR OBSERVATIONS")

    before = engine.get_statistics(grid)

    grid.update(1, 30, 20, True)
    grid.update(2, 30, 20, True)

    after = engine.get_statistics(grid)

    assert (
        after["total_entropy_bits"]
        < before["total_entropy_bits"]
    )

    print("Initial entropy:",
          before["total_entropy_bits"])

    print("Updated entropy:",
          after["total_entropy_bits"])

    print("TEST 4 PASSED")

    print("\nTEST 5: LIVE MAP ANALYSIS")

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    entropy_map = engine.calculate_entropy(
        probabilities
    )

    assert entropy_map.shape == probabilities.shape
    assert np.all(entropy_map >= 0)
    assert np.all(entropy_map <= 1)

    print("Map shape:", entropy_map.shape)

    print("Total entropy:",
          float(entropy_map.sum()))

    print("Mean entropy:",
          float(entropy_map.mean()))

    print("High uncertainty cells:",
          np.count_nonzero(entropy_map >= 0.9))

    np.save(
        "data/entropy_map.npy",
        entropy_map
    )

    print("TEST 5 PASSED")

    print("\nALL ENTROPY ENGINE TESTS PASSED")


if __name__ == "__main__":
    main()
