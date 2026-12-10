import numpy as np

from backend.app.exploration.trajectory_detector import (
    TrajectoryDetector
)

detector = TrajectoryDetector(
    speed=2.0,
    min_separation=7.0
)

def trajectory(points, times):
    return {
        "points": np.asarray(points, dtype=float),
        "times": np.asarray(times, dtype=float),
        "duration": float(times[-1])
    }

tests = [
    (
        "Safe stationary separation",
        trajectory([[0, 0]], [0]),
        trajectory([[0, 8]], [0]),
        False
    ),
    (
        "Exact 7 metre separation",
        trajectory([[0, 0]], [0]),
        trajectory([[0, 7]], [0]),
        False
    ),
    (
        "Sub-threshold numerical violation",
        trajectory([[0, 0]], [0]),
        trajectory([[0, 7-5e-10]], [0]),
        True
    ),
    (
        "Crossing trajectories",
        trajectory([[-10, 0], [10, 0]], [0, 10]),
        trajectory([[0, -10], [0, 10]], [0, 10]),
        True
    ),
    (
        "Parallel safe movement",
        trajectory([[0, 0], [20, 0]], [0, 10]),
        trajectory([[0, 8], [20, 8]], [0, 10]),
        False
    ),
    (
        "Moving drone near failed stationary drone",
        trajectory([[-10, 6], [10, 6]], [0, 10]),
        trajectory([[0, 0]], [0]),
        True
    ),
    (
        "Safe movement away from initial boundary",
        trajectory([[0, 0], [0, -10]], [0, 5]),
        trajectory([[0, 7]], [0]),
        False
    ),
    (
        "Conflict between waypoint times",
        trajectory([[-10, 0], [10, 0]], [0, 10]),
        trajectory([[0, 6.9]], [0]),
        True
    ),
    (
        "Delayed movement conflict",
        trajectory(
            [[-10, 0], [-10, 0], [10, 0]],
            [0, 5, 15]
        ),
        trajectory([[0, 0]], [0]),
        True
    ),
    (
        "Very slow approach across threshold",
        trajectory([[0, 0]], [0]),
        trajectory(
            [[0, 7.0000001], [0, 6.9999999]],
            [0, 10]
        ),
        True
    )
]

passed = 0

for name, first, second, expected in tests:
    result = detector.compare(first, second)

    assert result["conflict"] == expected, (
        name, result
    )

    passed += 1

    print(
        f"PASS: {name} | "
        f"Minimum={result['minimum_distance_m']:.12f} m"
    )

print(f"\nRESULT: {passed}/{len(tests)} PASSED")
