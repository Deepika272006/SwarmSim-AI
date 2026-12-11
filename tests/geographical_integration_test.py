import hashlib
import json
import os
import tempfile

from pathlib import Path

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)

from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)

lat = 20.722450
lon = 79.189453

deployment = {
    "origin": {
        "latitude": lat,
        "longitude": lon
    }
}


def create_mission():

    configuration = MissionConfiguration(
        mission_id="GEO-INTEGRATION-TEST",
        enable_checkpoints=False
    )

    return UnifiedMissionOrchestrator(
        configuration,
        deployment=deployment,
        environment_profile="rural"
    )


original = os.getcwd()

with tempfile.TemporaryDirectory() as tmp:

    os.chdir(tmp)

    try:

        mission = create_mission()

        assert mission.engine.environment.source == "synthetic"

        print("PASS 1: Offline mission initialization")

        key = f"v1:{lat:.7f}:{lon:.7f}"

        digest = hashlib.sha256(
            key.encode()
        ).hexdigest()[:20]

        directory = Path(
            "data/geographical_environments"
        )

        directory.mkdir(parents=True)

        cache = directory / f"{digest}.json"

        fixture = {
            "source": "OpenStreetMap",
            "latitude": lat,
            "longitude": lon,
            "obstacles": [
                {
                    "name": "TEST_BUILDING",
                    "north_min": 40,
                    "north_max": 50,
                    "east_min": 30,
                    "east_max": 40
                }
            ]
        }

        cache.write_text(json.dumps(fixture))

        mission = create_mission()

        environment = mission.engine.environment

        assert environment.geographical_available

        assert environment.obstacles == fixture["obstacles"]

        print("PASS 2: Cached geometry injected into mission")

        assert len(mission.engine.mappers) == 10

        print("PASS 3: Ten drone LiDAR mappers initialized")

        snapshot = mission.snapshot()["environment"]

        assert snapshot["source"] == "OpenStreetMap"

        assert snapshot["geographical_available"] is True

        assert snapshot["obstacles"] == environment.obstacles

        print("PASS 4: Mission snapshot geometry synchronized")

        mission.engine.require_safe()

        print("PASS 5: Safe launch validated")

        state = next(iter(mission.engine.sim.states.values()))

        fixture["obstacles"] = [
            {
                "name": "BLOCKED_LAUNCH",
                "north_min": state.north - 2,
                "north_max": state.north + 2,
                "east_min": state.east - 2,
                "east_max": state.east + 2
            }
        ]

        cache.write_text(json.dumps(fixture))

        try:

            create_mission()

        except Exception as error:

            if "OBSTACLE_POSITION" not in str(error):
                raise

            print("PASS 6: Unsafe launch rejected")
            print("Safety response:", error)

        else:

            raise AssertionError(
                "Unsafe launch was accepted"
            )

    finally:

        os.chdir(original)

print("=" * 60)
print("ALL GEOGRAPHICAL INTEGRATION TESTS PASSED")
print("=" * 60)
