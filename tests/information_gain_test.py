import numpy as np

from backend.app.exploration.information_gain import InformationGain
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    engine = InformationGain()
    grid = OccupancyGrid()

    print("=" * 60)
    print("SWARMSIM AI - INFORMATION GAIN")
    print("=" * 60)

    print("\nTEST 1: UNKNOWN CELL")

    unknown = float(engine.calculate_gain(0.5))

    assert np.isclose(unknown, 0.2780719)

    print(f"Expected gain: {unknown:.6f} bits")
    print("TEST 1 PASSED")

    print("\nTEST 2: CERTAIN CELLS")

    assert np.isclose(engine.calculate_gain(0), 0)
    assert np.isclose(engine.calculate_gain(1), 0)

    print("Certain cells provide zero information gain")
    print("TEST 2 PASSED")

    print("\nTEST 3: UNCERTAINTY PRIORITIZATION")

    for p in [0.01, 0.2, 0.5, 0.8, 0.99]:

        gain = float(engine.calculate_gain(p))

        print(
            f"Probability: {p:.2f} | "
            f"Gain: {gain:.6f} bits"
        )

    assert engine.calculate_gain(0.5) > \
           engine.calculate_gain(0.2)

    assert np.isclose(
        engine.calculate_gain(0.2),
        engine.calculate_gain(0.8)
    )

    print("TEST 3 PASSED")

    print("\nTEST 4: SENSOR QUALITY")

    weak = InformationGain(0.6)
    strong = InformationGain(0.9)

    assert strong.calculate_gain(0.5) > \
           weak.calculate_gain(0.5)

    print("More accurate sensors provide higher gain")
    print("TEST 4 PASSED")

    print("\nTEST 5: LIVE MAP INFORMATION GAIN")

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    gain_map = engine.calculate_gain(probabilities)

    assert gain_map.shape == probabilities.shape
    assert np.all(gain_map >= 0)

    np.save(
        "data/information_gain_map.npy",
        gain_map
    )

    print("Map shape:", gain_map.shape)
    print("Total potential gain:", gain_map.sum())
    print("Maximum cell gain:", gain_map.max())

    print("TEST 5 PASSED")

    print("\nTEST 6: REGIONAL INFORMATION GAIN")

    before = engine.estimate_region_gain(
        grid, 30, 20
    )

    for n in range(25, 36):
        for e in range(15, 26):
            for _ in range(3):
                grid.update(1, n, e, False)

    after = engine.estimate_region_gain(
        grid, 30, 20
    )

    assert after["estimated_gain_bits"] < \
           before["estimated_gain_bits"]

    print("Before exploration:", before)
    print("After exploration:", after)

    print("TEST 6 PASSED")

    print("\nALL INFORMATION GAIN TESTS PASSED")


if __name__ == "__main__":
    main()
