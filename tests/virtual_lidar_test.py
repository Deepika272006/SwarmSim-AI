from backend.app.mapping.virtual_environment import VirtualEnvironment
from backend.app.mapping.virtual_lidar import VirtualLiDAR


def main():

    environment = VirtualEnvironment()
    lidar = VirtualLiDAR(environment)

    print("=" * 60)
    print("SWARMSIM AI - VIRTUAL LIDAR")
    print("=" * 60)

    print("\nTEST 1: ENVIRONMENT VALIDATION")

    assert environment.is_occupied(40, 20)
    assert not environment.is_occupied(25, 20)

    print("Buildings and free space verified")
    print("TEST 1 PASSED")

    print("\nTEST 2: 360 DEGREE SCAN")

    measurements = lidar.scan(25, 20)

    assert len(measurements) == 72

    print("Total rays:", len(measurements))
    print("TEST 2 PASSED")

    print("\nTEST 3: OBSTACLE DETECTION")

    forward = next(
        m for m in measurements
        if m["angle"] == 0
    )

    assert forward["hit"]
    assert abs(forward["distance"] - 10) <= 0.25

    print("Obstacle detected:", forward["hit"])
    print("Obstacle distance:", forward["distance"], "m")
    print("TEST 3 PASSED")

    print("\nTEST 4: FREE SPACE DETECTION")

    backward = next(
        m for m in measurements
        if m["angle"] == 180
    )

    assert not backward["hit"]
    assert backward["distance"] == 20

    print("No obstacle within 20 m")
    print("TEST 4 PASSED")

    print("\nTEST 5: RANGE VALIDATION")

    assert all(
        0 <= m["distance"] <= 20
        for m in measurements
    )

    print("All measurements within sensor range")
    print("TEST 5 PASSED")

    hits = sum(
        m["hit"] for m in measurements
    )

    print("\nSCAN SUMMARY")
    print("Total rays:", len(measurements))
    print("Obstacle hits:", hits)
    print("Free rays:", len(measurements) - hits)

    print("\nALL VIRTUAL LIDAR TESTS PASSED")


if __name__ == "__main__":
    main()
