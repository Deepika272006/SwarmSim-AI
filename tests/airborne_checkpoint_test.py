from tempfile import TemporaryDirectory

from backend.app.storage.swarm_state_serializer import (
    capture, restore
)
from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)
from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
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

    started = e.sim.simulation_time

    e.preflight()
    e.takeoff()
    e.scan_swarm()
    e.step(0.1)

    progress = MissionProgress(
        started_at=started,
        initial_coverage=m.coverage()
    )

    e.transition("EXPLORATION")
    e.step(0.1)

    m.started = True

    assert m.stationary()
    assert all(
        s.armed and s.altitude >= 5
        for s in e.sim.states.values()
    )

    print("PASS: ten drones airborne and stationary")

    before = capture(m, progress)

    with TemporaryDirectory() as directory:
        store = SwarmCheckpointStore(
            directory + "/airborne.db"
        )

        store.save("AIRBORNE-TEST", before)

        loaded = store.load("AIRBORNE-TEST")

        r, p = restore(loaded["state"])

    print("PASS: airborne SQLite checkpoint restored")

    assert r.engine.phase == "EXPLORATION"
    assert r.stationary()

    print("PASS: exploration phase preserved")

    after = capture(r, p)

    for key in (
        "drone", "mapping", "network",
        "roles", "safety", "progress"
    ):
        assert before[key] == after[key], key

    print("PASS: all six state modules preserved")

    assert r.coverage() == m.coverage()
    assert r.coverage()["observed_cells"] > 0

    print("PASS: collected map coverage preserved")

    assert (
        r.engine.sim.simulation_time
        == e.sim.simulation_time
    )

    print("PASS: simulation clock preserved")

    assert (
        r.engine.sim.minimum_separation()
        >= r.engine.minimum_separation
    )

    r.engine.require_safe()

    print("PASS: restored swarm safety verified")

    assert r.engine.get_exploration_plan() is None

    print("PASS: obsolete movement plan discarded")

    positions = {
        d: (s.north, s.east, s.altitude)
        for d, s in r.engine.sim.states.items()
    }

    r.engine.step(0.1)

    assert positions == {
        d: (s.north, s.east, s.altitude)
        for d, s in r.engine.sim.states.items()
    }

    print("PASS: no automatic movement after restore")

    plan = r.engine.get_exploration_plan()

    assert plan is not None

    assert (
        plan["plan_id"]
        > before["exploration"]["stats"]["planning_cycles"]
    )

    print("PASS: fresh exploration plan generated")

    r.engine.land()

    assert r.engine.phase == "COMPLETED"
    assert all(
        not s.armed and s.altitude <= 0.001
        for s in r.engine.sim.states.values()
    )

    print("PASS: restored swarm landed safely")

    print("\nALL 11 AIRBORNE CHECKPOINT TESTS PASSED")


if __name__ == "__main__":
    main()
