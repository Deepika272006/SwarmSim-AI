from tempfile import TemporaryDirectory

from backend.app.storage.mission_resume import prepare_resume
from backend.app.storage.mission_checkpoint_manager import (
    MissionCheckpointManager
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


def rejected(error, action, name):
    try:
        action()
    except error:
        print("PASS:", name)
    else:
        raise AssertionError(name)


def main():
    e = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )

    m = AutonomousExplorationMission(e, max_cycles=3)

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

    with TemporaryDirectory() as directory:

        db = directory + "/resume.db"

        manager = MissionCheckpointManager(
            "RESUME-TEST", db
        )

        manager.save(
            m, progress, "MISSION_INITIALIZED"
        )

        rejected(
            ValueError,
            lambda: prepare_resume("MISSING", db),
            "missing checkpoint rejected"
        )

        rejected(
            PermissionError,
            lambda: prepare_resume("RESUME-TEST", db),
            "missing approval rejected"
        )

        rejected(
            PermissionError,
            lambda: prepare_resume(
                "RESUME-TEST", db,
                approve=lambda review: False
            ),
            "refused approval respected"
        )

        r, p, review = prepare_resume(
            "RESUME-TEST", db,
            approve=lambda review: True
        )

        assert r.stationary()
        assert r.engine.phase == "EXPLORATION"

        print("PASS: approved continuation prepared")

        assert r.checkpoint_manager.revision == 1

        print("PASS: existing checkpoint revision retained")

        assert p.next_cycle_id == 1
        assert p.previous_plan_id == 0

        print("PASS: mission progress retained")

        assert r.engine.get_exploration_plan() is None

        print("PASS: obsolete movement plan discarded")

        assert r.engine.sim.simulation_time == e.sim.simulation_time

        for d, s in r.engine.sim.states.items():
            original = e.sim.states[d]

            assert (
                s.north, s.east, s.altitude
            ) == (
                original.north,
                original.east,
                original.altitude
            )

        print("PASS: no movement during preparation")

        assert manager.latest()["revision"] == 1

        print("PASS: preparation does not overwrite checkpoint")

        rejected(
            RuntimeError,
            r.run,
            "normal takeoff restart blocked"
        )

        e.land()

        progress.termination_reason = "TEST_COMPLETED"

        manager.save(
            m, progress, "MISSION_FINISHED"
        )

        rejected(
            RuntimeError,
            lambda: prepare_resume(
                "RESUME-TEST", db,
                approve=lambda review: True
            ),
            "completed mission cannot resume"
        )

    print("\nALL 11 RESUME PREPARATION TESTS PASSED")


if __name__ == "__main__":
    main()
