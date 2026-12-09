from copy import deepcopy
from tempfile import TemporaryDirectory

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)
from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)
from backend.app.storage.swarm_state_serializer import (
    capture, restore
)
from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
)


def main():

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            "STATS-CHECKPOINT",
            enable_checkpoints=False
        )
    )

    mission = orchestrator.mission
    engine = mission.engine

    engine.preflight()
    engine.takeoff()
    engine.scan_swarm()
    engine.step(0.1)
    engine.transition("EXPLORATION")
    engine.step(0.1)

    mission.started = True

    stats = {
        "execution_requests": 3,
        "completed_schedules": 2,
        "interrupted_schedules": 1,
        "completed_tasks": 8,
        "simulation_steps": 250,
        "distance_travelled_m": 150.5
    }

    mission.executor.stats = deepcopy(stats)

    mission.pending_recovery_tasks = [{
        "drone_id": 4,
        "target_key": "R090C050",
        "north": 40.5,
        "east": 0.5,
        "row": 90,
        "col": 50
    }]

    progress = MissionProgress(
        started_at=0.0,
        initial_coverage=mission.coverage()
    )

    state = capture(mission, progress)

    assert state["executor_statistics"] == stats

    print("PASS: executor statistics captured")

    with TemporaryDirectory() as directory:

        store = SwarmCheckpointStore(
            directory + "/statistics.db"
        )

        revision = store.save(
            "STATS-CHECKPOINT",
            state,
            expected_revision=0
        )

        assert revision == 1

        saved = store.load("STATS-CHECKPOINT")

        assert saved["state"][
            "executor_statistics"
        ] == stats

        print("PASS: SQLite statistics persistence")

        restored, restored_progress = restore(
            saved["state"]
        )

        assert restored.executor.stats == stats

        print("PASS: executor statistics restored")

        assert restored.stationary()

        print("PASS: restoration remains stationary")

        assert restored.pending_recovery_tasks == (
            mission.pending_recovery_tasks
        )

        print("PASS: inactive recovery tasks restored")

        restored.executor.stats[
            "execution_requests"
        ] += 1

        second = capture(
            restored,
            restored_progress
        )

        assert second["executor_statistics"][
            "execution_requests"
        ] == 4

        print("PASS: cumulative counters preserved")

        assert second["pending_recovery_tasks"] == (
            state["pending_recovery_tasks"]
        )

        print("PASS: pending tasks survive recapture")

        revision = store.save(
            "STATS-CHECKPOINT",
            second,
            expected_revision=1
        )

        assert revision == 2

        again, _ = restore(
            store.load("STATS-CHECKPOINT")["state"]
        )

        assert again.executor.stats[
            "execution_requests"
        ] == 4

        assert again.pending_recovery_tasks == (
            mission.pending_recovery_tasks
        )

        print("PASS: repeated checkpoint restoration")

        legacy = deepcopy(state)
        del legacy["executor_statistics"]

        old, _ = restore(legacy)

        assert all(
            value == 0
            for value in old.executor.stats.values()
        )

        print("PASS: legacy checkpoint compatibility")

        invalid = deepcopy(state)

        invalid["executor_statistics"][
            "completed_tasks"
        ] = -1

        try:
            restore(invalid)
        except ValueError:
            print("PASS: corrupted statistics rejected")
        else:
            raise AssertionError(
                "Invalid statistics accepted"
            )

    print("\nALL 10 STATISTICS CHECKPOINT TESTS PASSED")


if __name__ == "__main__":
    main()
