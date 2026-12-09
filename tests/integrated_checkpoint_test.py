from copy import deepcopy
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
    progress = MissionProgress()

    state = capture(m, progress)

    print("PASS: integrated checkpoint captured")

    with TemporaryDirectory() as directory:
        store = SwarmCheckpointStore(
            directory + "/checkpoint.db"
        )

        revision = store.save("TEST-MISSION", state)

        loaded = store.load("TEST-MISSION")

        assert revision == loaded["revision"] == 1
        assert loaded["state"] == state

        print("PASS: integrated SQLite persistence")

        restored, p = restore(loaded["state"])

    assert len(restored.engine.sim.states) == 10
    assert restored.stationary()
    assert p.capture() == progress.capture()

    print("PASS: ten drone integrated restoration")

    assert restored.engine.sim is not e.sim
    assert restored.engine.maps is not e.maps

    print("PASS: independent restored engine")

    assert restored.engine.continuous_mapper.sim is restored.engine.sim
    assert restored.engine.role_controller.sim is restored.engine.sim

    for d in restored.engine.maps:
        assert (
            restored.engine.maps[d]
            is restored.engine.mappers[d].local_map
        )

    print("PASS: internal object references preserved")

    assert restored.started
    assert restored.engine.exploration_controller.current_plan is None

    try:
        restored.run()
    except RuntimeError:
        print("PASS: automatic mission restart blocked")
    else:
        raise AssertionError("Unsafe automatic restart")

    bad = deepcopy(state)
    bad["version"] = 99

    try:
        restore(bad)
    except ValueError:
        print("PASS: invalid checkpoint rejected")
    else:
        raise AssertionError("Invalid version accepted")

    print("ALL 7 INITIAL INTEGRATION TESTS PASSED")


if __name__ == "__main__":
    main()
