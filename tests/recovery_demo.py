"""Interactive demo: D02 fails one second into exploration; you decide."""
from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)
from backend.app.mission.unified_mission_engine import UnifiedMissionEngine
from backend.app.mission.coordinate_converter import CoordinateConverter

engine = UnifiedMissionEngine(
    CoordinateConverter(47.3979709, 8.5461636), reference_altitude=488.218,
    continuous_mode=True, autonomous_exploration=True)
original = engine.step
start = []


def step(dt=0.1):
    original(dt)
    if engine.phase == "EXPLORATION":
        start.append(engine.sim.simulation_time)
        if (engine.sim.simulation_time - start[0] >= 1.0
                and not engine.sim.states[2].failed and len(start) < 40):
            print("INJECTED FAILURE: D02")
            engine.sim.inject_failure(2)


def approve(report):
    print("\nRECOVERY REVIEW")
    for key, value in report.items():
        print(f"  {key}: {value}")
    return input("Type yes to resume: ").strip().lower() == "yes"


engine.step = step
r = AutonomousExplorationMission(engine, approve_recovery=approve).run()
print("\nStatus:", r["mission_status"], "| isolated:", r["isolated_drones"])
for recovery in r["recoveries"]:
    print("Reassignments:", recovery.get("reassignments"))
