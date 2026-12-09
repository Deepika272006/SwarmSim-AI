from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)


def main():

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            "RESERVED-DRONE-TEST",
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

    target = {
        "drone_id": 2,
        "target_key": "R030C059",
        "north": -19.5,
        "east": 9.5,
        "row": 30,
        "col": 59
    }

    before = engine.sim.simulation_time

    routes, records = mission.recovery.reassign(
        mission.executor,
        [target],
        reserved=set(range(1, 11))
    )

    assert routes == []
    print("PASS: reserved drones cannot be assigned")

    assert len(records) == 1
    assert records[0]["to"] is None

    print("PASS: unavailable replacement recorded")

    assert records[0]["reason"] == "NO_SAFE_REPLACEMENT"

    print("PASS: no unsafe fallback assignment")

    assert records[0]["target_key"] == target["target_key"]

    print("PASS: unresolved target identity preserved")

    assert engine.sim.simulation_time == before
    assert mission.stationary()

    print("PASS: reassignment caused no movement")

    engine.require_safe()

    print("PASS: swarm remains safe")

    print("\nALL 6 RESERVED DRONE TESTS PASSED")


if __name__ == "__main__":
    main()
