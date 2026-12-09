from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)
from backend.app.storage.recovery_resume_validator import (
    validate_recovery_resume
)


def reject(mission, name):

    try:
        validate_recovery_resume(mission)
    except RuntimeError:
        print("PASS:", name)
    else:
        raise AssertionError(name)


def main():

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            "RECOVERY-VALIDATOR",
            enable_checkpoints=False
        )
    )

    mission = orchestrator.mission
    engine = mission.engine
    executor = mission.executor

    reject(mission, "IDLE continuation rejected")

    engine.preflight()
    engine.takeoff()
    engine.transition("EXPLORATION")

    review = validate_recovery_resume(mission)

    assert len(review["healthy_drones"]) == 10

    print("PASS: healthy continuation validated")

    engine.sim.inject_failure(6)

    reject(mission, "Unisolated failure rejected")

    executor.isolated = frozenset({6})

    reject(mission, "Safety isolation mismatch rejected")

    executor.runtime_monitor.isolated = frozenset({6})

    reject(mission, "Missing recovery history rejected")

    mission.recovery.history.append({
        "failed_drones": [6],
        "verified": True,
        "approved": False,
        "checks": {"safe": True}
    })

    reject(mission, "Unapproved recovery rejected")

    mission.recovery.history[-1]["approved"] = True

    review = validate_recovery_resume(mission)

    assert review["isolated_drones"] == [6]
    assert len(review["healthy_drones"]) == 9

    print("PASS: approved isolated failure validated")

    state = engine.sim.states[6]

    state.velocity_north = 1.0

    reject(mission, "Moving failed drone rejected")

    state.velocity_north = 0.0

    state.target_north = state.north + 1

    reject(mission, "Failed drone active target rejected")

    state.target_north = state.north

    healthy = engine.sim.states[1]
    battery = healthy.battery

    healthy.battery = 20

    reject(mission, "Low battery rejected")

    healthy.battery = battery

    executor.runtime_monitor.latched = True

    reject(mission, "Active safety latch rejected")

    print("\nALL 11 RECOVERY VALIDATOR TESTS PASSED")


if __name__ == "__main__":
    main()
