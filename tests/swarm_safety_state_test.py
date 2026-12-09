from copy import deepcopy

from backend.app.storage.swarm_safety_state import capture, restore

from backend.app.exploration.autonomous_trajectory_executor import (
    AutonomousTrajectoryExecutor
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


def new():
    e = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )

    return AutonomousTrajectoryExecutor(e).runtime_monitor


def main():
    m = new()
    m.minimum_predicted = 6.5

    clean = capture(m)

    n = new()
    restore(n, clean)

    assert capture(n) == clean
    print("PASS: clean safety state round trip")

    m.emergency_hold("TEST_SAFETY_STOP")
    stopped = capture(m)

    n = new()
    restore(n, stopped)

    assert capture(n) == stopped
    assert n.latched

    print("PASS: emergency latch and history restored")

    result = n.evaluate({}, {}, [], 0.1)

    assert not result["approved"]
    assert result["status"] == "SAFETY_LATCHED"

    print("PASS: restored latch blocks movement")

    before = capture(n)

    try:
        restore(n, clean)
    except ValueError:
        assert capture(n) == before
        print("PASS: existing latch cannot be cleared")
    else:
        raise AssertionError("Latch cleared")

    cases = [
        (
            "invalid isolation",
            lambda p: p.update(isolated=[99])
        ),
        (
            "negative safety counter",
            lambda p: p["stats"].update(pairs_checked=-1)
        ),
        (
            "unsafe minimum separation",
            lambda p: p.update(minimum_predicted=2.0)
        ),
        (
            "temporary relay permission",
            lambda p: p.update(movable_roles=["RELAY"])
        ),
        (
            "clock mismatch",
            lambda p: p.update(clock=99)
        ),
        (
            "inconsistent latch history",
            lambda p: p.update(events=[])
        )
    ]

    for name, mutate in cases:
        n = new()
        before = capture(n)
        bad = deepcopy(stopped)
        mutate(bad)

        try:
            restore(n, bad)
        except ValueError:
            assert capture(n) == before
            print("PASS:", name, "rejected atomically")
        else:
            raise AssertionError(name)

    print("ALL 10 SAFETY STATE TESTS PASSED")


if __name__ == "__main__":
    main()
