from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()

    print("=" * 60)
    print("SWARMSIM AI - COLLECTIVE INTELLIGENCE")
    print("=" * 60)

    print("\nTEST 1: UNKNOWN ENVIRONMENT")

    probability = grid.get_probability(30, 20)

    assert probability == 0.5

    print("Initial probability:", probability)
    print("TEST 1 PASSED")

    print("\nTEST 2: OBSTACLE DETECTION")

    grid.update(1, 30, 20, True)

    probability = grid.get_probability(30, 20)

    assert probability >= 0.79

    print(f"D01 observation: {probability:.4f}")
    print("TEST 2 PASSED")

    print("\nTEST 3: COLLABORATIVE SENSOR FUSION")

    grid.update(2, 30, 20, True)

    probability = grid.get_probability(30, 20)

    assert probability > 0.9

    print(f"D01 + D02 fusion: {probability:.4f}")
    print("TEST 3 PASSED")

    print("\nTEST 4: CONFLICTING OBSERVATION")

    grid.update(3, 30, 20, False)

    probability = grid.get_probability(30, 20)

    assert 0.79 <= probability <= 0.81

    print(f"Updated probability: {probability:.4f}")
    print("TEST 4 PASSED")

    print("\nTEST 5: FREE SPACE DETECTION")

    grid.update(4, 40, 20, False)

    probability = grid.get_probability(40, 20)

    assert probability <= 0.21

    print(f"Occupancy probability: {probability:.4f}")
    print("TEST 5 PASSED")

    print("\nTEST 6: TEN-DRONE CONTRIBUTION")

    for drone_id in range(1, 11):

        grid.update(
            drone_id,
            50,
            drone_id * 5,
            False
        )

    statistics = grid.get_statistics()

    assert statistics["contributing_drones"] == 10

    print("All ten drones contributed")
    print("TEST 6 PASSED")

    print("\nTEST 7: MAP BOUNDARY VALIDATION")

    assert not grid.update(
        1, 1000, 1000, True
    )

    print("Out-of-bounds observation rejected")
    print("TEST 7 PASSED")

    print("\nSHARED MAP STATISTICS")

    for key, value in statistics.items():
        print(f"{key}: {value}")

    print("\nALL OCCUPANCY GRID TESTS PASSED")


if __name__ == "__main__":
    main()
