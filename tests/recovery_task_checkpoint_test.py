from tempfile import TemporaryDirectory
from copy import deepcopy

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
from backend.app.storage.recovery_task_state import replan


def main():

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            "TASK-CHECKPOINT",
            enable_checkpoints=False
        )
    )

    mission = orchestrator.mission
    engine = mission.engine

    engine.preflight()
    engine.takeoff()
    engine.scan_swarm()
    engine.transition("EXPLORATION")
    engine.step(0.1)

    mission.started = True

    progress = MissionProgress(
        started_at=0.0,
        initial_coverage=mission.coverage()
    )

    route = {
        "drone_id": 3,
        "target_key": "R060C070",
        "requested_target": {
            "north": 10.5,
            "east": 20.5,
            "row": 60,
            "col": 70
        },
        "waypoints": [{"north": 999}],
        "execution_approved": False
    }

    mission.executor.priority_routes = [route]

    state = capture(mission, progress)

    assert len(state["pending_recovery_tasks"]) == 1

    print("PASS: pending task included in checkpoint")

    task = state["pending_recovery_tasks"][0]

    assert "waypoints" not in task

    print("PASS: old trajectory excluded")

    with TemporaryDirectory() as directory:

        store = SwarmCheckpointStore(
            directory + "/tasks.db"
        )

        revision = store.save(
            "TASK-CHECKPOINT",
            state,
            expected_revision=0
        )

        assert revision == 1

        saved = store.load("TASK-CHECKPOINT")

        assert saved["state"][
            "pending_recovery_tasks"
        ] == state["pending_recovery_tasks"]

        print("PASS: SQLite task persistence")

        restored, restored_progress = restore(
            saved["state"]
        )

        assert restored.pending_recovery_tasks == (
            state["pending_recovery_tasks"]
        )

        print("PASS: pending task restored")

        assert restored.executor.priority_routes == []

        print("PASS: no automatic trajectory replay")

        assert restored.stationary()

        print("PASS: restored swarm stationary")

        assert restored_progress.capture() == (
            progress.capture()
        )

        print("PASS: mission progress preserved")

        legacy = deepcopy(state)
        del legacy["pending_recovery_tasks"]

        old, _ = restore(legacy)

        assert old.pending_recovery_tasks == []

        print("PASS: older checkpoints remain readable")

        invalid = deepcopy(state)

        invalid["pending_recovery_tasks"][0][
            "drone_id"
        ] = 99

        try:
            restore(invalid)
        except ValueError:
            print("PASS: corrupted pending task rejected")
        else:
            raise AssertionError("Invalid task restored")

        routes, outcomes = replan(
            restored,
            restored.pending_recovery_tasks
        )

        assert len(outcomes) == 1
        assert restored.stationary()
        assert restored.executor.priority_routes == []

        print("PASS: replanning does not command movement")

        print("\nREPLANNING OUTCOME:", outcomes)

    print("\nALL 10 TASK CHECKPOINT TESTS PASSED")


if __name__ == "__main__":
    main()
