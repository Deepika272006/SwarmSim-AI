import numpy as np

from backend.app.exploration.trajectory_scheduler import (
    TrajectoryScheduler
)

scheduler = TrajectoryScheduler(
    speed=2.0,
    min_separation=7.0
)


def trajectory(points, times):
    return {
        "points": np.asarray(points, dtype=float),
        "times": np.asarray(times, dtype=float),
        "duration": float(times[-1])
    }


def check(name, separation, expected):
    trajectories = {
        1: trajectory([[0, 0]], [0]),
        2: trajectory([[separation, 0]], [0])
    }

    result = scheduler.schedule(trajectories)

    assert result["status"] == expected, result

    print(
        "PASS:", name,
        "| separation:", separation,
        "| status:", result["status"]
    )


check(
    "Unsafe separation rejected",
    6.999,
    "UNRESOLVED_CONFLICTS"
)

check(
    "Floating-point boundary rejected",
    6.999999999999999,
    "UNRESOLVED_CONFLICTS"
)

check(
    "Exact boundary conservatively rejected",
    7.0,
    "UNRESOLVED_CONFLICTS"
)

check(
    "Inside planning margin rejected",
    7.0000005,
    "UNRESOLVED_CONFLICTS"
)

check(
    "Above planning margin approved",
    7.000002,
    "SCHEDULE_APPROVED"
)

check(
    "Normal safe separation approved",
    9.0,
    "SCHEDULE_APPROVED"
)

print("\nALL 6 SCHEDULER BOUNDARY TESTS PASSED")
