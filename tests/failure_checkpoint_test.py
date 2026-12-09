from tempfile import TemporaryDirectory

from backend.app.storage.swarm_state_serializer import (
    capture, restore
)
from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
)
from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)
from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)
from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)
from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)


def main():
    e = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )

    m = AutonomousExplorationMission(e)

    e.preflight()
    e.takeoff()
    e.scan_swarm()
    e.step(0.1)

    progress = MissionProgress(
        started_at=0.0,
        initial_coverage=m.coverage()
    )

    e.transition("EXPLORATION")
    e.step(0.1)

    m.started = True

    e.sim.inject_failure(6)
    e.step(0.1)

    assert e.sim.states[6].failed

    print("PASS: D06 failure injected")

    m.executor.isolated = frozenset({6})
    monitor = m.executor.runtime_monitor
    monitor.isolated = frozenset({6})

    monitor.emergency_hold("CHECKPOINT_FAILURE_TEST")

    assert monitor.latched
    assert m.stationary()

    print("PASS: emergency safety latch activated")

    e.abort("CHECKPOINT_FAILURE_TEST")

    state = capture(m, progress)

    with TemporaryDirectory() as directory:
        store = SwarmCheckpointStore(
            directory + "/failure.db"
        )

        store.save("FAILURE-TEST", state)
        loaded = store.load("FAILURE-TEST")

        r, p = restore(loaded["state"])

    print("PASS: failure checkpoint restored")

    assert r.engine.sim.states[6].failed
    assert not r.engine.sim.agents[6].connected

    print("PASS: failed drone remains unavailable")

    assert r.executor.isolated == frozenset({6})
    assert (
        r.executor.runtime_monitor.isolated
        == r.executor.isolated
    )

    print("PASS: isolation references synchronized")

    assert r.executor.runtime_monitor.latched
    assert r.engine.phase == "ABORTED"

    print("PASS: emergency latch and aborted phase preserved")

    result = r.executor.runtime_monitor.evaluate(
        {}, {}, [], 0.1
    )

    assert not result["approved"]
    assert result["status"] == "SAFETY_LATCHED"

    print("PASS: movement approval blocked")

    assert (
        r.executor.runtime_monitor.events
        == monitor.events
    )

    print("PASS: safety event history preserved")

    assert r.stationary()

    for d, s in r.engine.sim.states.items():
        original = e.sim.states[d]

        assert (
            s.north, s.east, s.altitude
        ) == (
            original.north,
            original.east,
            original.altitude
        )

    print("PASS: restoration caused no drone movement")

    try:
        r.run()
    except RuntimeError:
        print("PASS: unsafe automatic restart blocked")
    else:
        raise AssertionError("Unsafe restart accepted")

    print("\nALL 10 FAILURE CHECKPOINT TESTS PASSED")


if __name__ == "__main__":
    main()
