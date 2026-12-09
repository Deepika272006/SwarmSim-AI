from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.mapping.virtual_environment import VirtualEnvironment
from backend.app.mapping.virtual_lidar import VirtualLiDAR
from backend.app.mapping.sensor_fusion import SensorFusion


def main():

    grid = OccupancyGrid()
    environment = VirtualEnvironment()
    lidar = VirtualLiDAR(environment)
    fusion = SensorFusion(grid)

    print("=" * 60)
    print("SWARMSIM AI - COLLABORATIVE SENSOR FUSION")
    print("=" * 60)

    print("\nTEST 1: AUTOMATIC MAP UPDATE")

    scan = lidar.scan(25, 20)

    result = fusion.integrate_scan(
        1, 1, 25, 20, scan
    )

    assert result["updated_cells"] > 0
    assert result["occupied_cells"] > 0

    print(result)
    print("TEST 1 PASSED")

    print("\nTEST 2: OBSTACLE AND FREE SPACE")

    obstacle = grid.get_probability(35, 20)
    free = grid.get_probability(30, 20)

    assert obstacle >= 0.7
    assert free <= 0.3

    print("Obstacle probability:", obstacle)
    print("Free space occupancy:", free)
    print("TEST 2 PASSED")

    print("\nTEST 3: DUPLICATE SCAN PREVENTION")

    before = grid.get_statistics()

    result = fusion.integrate_scan(
        1, 1, 25, 20, scan
    )

    assert result["status"] == "DUPLICATE_SCAN"
    assert grid.get_statistics() == before

    print("Repeated scan rejected")
    print("TEST 3 PASSED")

    print("\nTEST 4: COLLABORATIVE MAPPING")

    positions = [
        (25, 20),
        (25, 40),
        (25, 60),
        (25, 80),
        (25, 100),
        (55, 10),
        (55, 30),
        (55, 60),
        (55, 80),
        (55, 100)
    ]

    for drone_id, position in enumerate(
        positions, start=1
    ):

        north, east = position

        scan = lidar.scan(north, east)

        result = fusion.integrate_scan(
            drone_id, 2, north, east, scan
        )

        print(
            f"D{drone_id:02d}: "
            f"{result['updated_cells']} cells updated"
        )

    statistics = grid.get_statistics()

    assert statistics["contributing_drones"] == 10

    assert (
        statistics["observed_cells"]
        > before["observed_cells"]
    )

    print("TEST 4 PASSED")

    print("\nTEST 5: UNOBSERVED SPACE")

    assert grid.get_probability(-40, -40) == 0.5

    print("Unknown space remains unknown")
    print("TEST 5 PASSED")

    print("\nFINAL SHARED MAP STATISTICS")

    for key, value in statistics.items():
        print(f"{key}: {value}")

    print("\nALL SENSOR FUSION TESTS PASSED")


if __name__ == "__main__":
    main()
