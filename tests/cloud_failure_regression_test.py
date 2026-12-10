import json
import inspect

from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)
from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)
from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)
from backend.app.mission.mission_configuration import (
    MissionConfiguration
)


config = MissionConfiguration(
    mission_id="CLOUD-REGRESSION",
    drone_count=10,
    mission_altitude=20.0,
    minimum_separation=7.0,
    max_cycles=5,
    max_idle_cycles=3,
    max_recoveries=2,
    replan_interval=5.0,
    enable_recovery=True,
    enable_network_healing=True,
    enable_checkpoints=False
)

print("===== CONSTRUCTOR SIGNATURES =====")
print("Engine:", inspect.signature(UnifiedMissionEngine))
print("Mission:", inspect.signature(AutonomousExplorationMission))

engine_options = {
    "reference_altitude": 0.0,
    "continuous_mode": True,
    "autonomous_exploration": True,
    "mission_altitude": 20.0,
    "minimum_separation": 7.0
}

engine_parameters = inspect.signature(
    UnifiedMissionEngine
).parameters

engine = UnifiedMissionEngine(
    CoordinateConverter(21.698265, 78.925781),
    **{
        key: value
        for key, value in engine_options.items()
        if key in engine_parameters
    }
)

mission_parameters = inspect.signature(
    AutonomousExplorationMission
).parameters

mission_options = {
    "approve_recovery": lambda report: True,
    "approve_relay": lambda report: True,
    "max_cycles": 5,
    "max_idle_cycles": 3,
    "max_recoveries": 2,
    "configuration": config,
    "config": config
}

mission = AutonomousExplorationMission(
    engine,
    **{
        key: value
        for key, value in mission_options.items()
        if key in mission_parameters
    }
)

assert engine.minimum_separation == 7.0, (
    "Incorrect engine separation configuration"
)

original_step = engine.step
failure = {
    "injected": False,
    "time": None,
    "position": None
}


def step(dt=0.1):

    if (
        engine.phase == "EXPLORATION"
        and mission.executor.running
        and not failure["injected"]
    ):
        engine.sim.inject_failure(6)

        state = engine.sim.states[6]

        failure["injected"] = True
        failure["time"] = engine.sim.simulation_time
        failure["position"] = (
            state.north,
            state.east,
            state.altitude
        )

        print(
            "DETERMINISTIC FAILURE: D06",
            failure,
            flush=True
        )

    original_step(dt)


engine.step = step

print("\n===== STARTING CLOUD REGRESSION =====")

report = mission.run()

print("\n===== REGRESSION RESULTS =====")

for key in [
    "mission_status",
    "termination_reason",
    "cycles_attempted",
    "cycles_completed",
    "completed_tasks",
    "minimum_separation_m",
    "coverage_gain_cells",
    "total_distance_m",
    "simulation_duration_s",
    "isolated_drones",
    "healthy_landing_verified",
    "landing_verified"
]:
    print(f"{key}: {report.get(key)}")

print("\n===== CYCLE RESULTS =====")
print(json.dumps(report.get("cycles", []), indent=2))

print("\n===== CONFLICT DIAGNOSTICS =====")

for event in engine.events:
    if event.get("event") in (
        "PREDICTED_CONFLICT_DIAGNOSTICS",
        "RUNTIME_SAFETY_STOP"
    ):
        print(json.dumps(event, indent=2, default=str))

assert failure["injected"], "D06 failure was not injected"

assert failure["position"][2] == 20.0, (
    "Incorrect mission altitude"
)

assert report["minimum_separation_m"] >= 7.0, (
    "Measured separation violation"
)

print("\n===== FINAL VERDICT =====")

if (
    report["mission_status"] == "COMPLETED"
    and report["completed_tasks"] > 0
    and report["healthy_landing_verified"]
    and 6 in report["isolated_drones"]
):
    print("PASS: Early D06 failure successfully recovered")
else:
    print("FAIL: Cloud failure regression reproduced or mission incomplete")
    raise SystemExit(1)

