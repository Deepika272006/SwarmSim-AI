from tempfile import TemporaryDirectory

from backend.app.storage.mission_checkpoint_manager import (
    MissionCheckpointManager
)
from backend.app.storage.swarm_state_serializer import restore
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

    mission = AutonomousExplorationMission(
        e, max_cycles=1
    )

    with TemporaryDirectory() as directory:

        manager = MissionCheckpointManager(
            "AUTOMATIC-TEST",
            directory + "/automatic.db"
        )

        mission.checkpoint_manager = manager

        report = mission.run()

        assert report["mission_status"] == "COMPLETED"
        print("PASS: autonomous mission completed")

        assert manager.revision == 3
        print("PASS: three automatic checkpoints")

        assert [
            item["boundary"]
            for item in manager.history
        ] == [
            "MISSION_INITIALIZED",
            "CYCLE_COMPLETED",
            "MISSION_FINISHED"
        ]

        print("PASS: checkpoint boundary order")

        assert [
            item["revision"]
            for item in manager.history
        ] == [1, 2, 3]

        print("PASS: sequential checkpoint revisions")

        latest = manager.latest()

        assert latest["revision"] == 3
        assert (
            latest["state"]["checkpoint_boundary"]
            == "MISSION_FINISHED"
        )

        print("PASS: final checkpoint persisted")

        restored, progress = restore(latest["state"])

        assert restored.engine.phase == "COMPLETED"
        assert restored.stationary()

        print("PASS: completed mission restored")

        assert (
            progress.completed_tasks
            == report["completed_tasks"]
        )

        assert (
            progress.completed_cycles
            == report["cycles_completed"]
        )

        assert (
            progress.total_distance
            == report["total_distance_m"]
        )

        print("PASS: cumulative mission metrics preserved")

        assert all(
            not s.armed and s.altitude <= 0.001
            for s in restored.engine.sim.states.values()
        )

        print("PASS: restored landing state verified")

        try:
            MissionCheckpointManager(
                "AUTOMATIC-TEST",
                directory + "/automatic.db"
            )
        except ValueError:
            print("PASS: existing mission overwrite blocked")
        else:
            raise AssertionError("Existing mission overwritten")

    print("\nALL 9 AUTOMATIC CHECKPOINT TESTS PASSED")


if __name__ == "__main__":
    main()
