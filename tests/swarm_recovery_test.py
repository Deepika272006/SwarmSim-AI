import sys

from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)
from backend.app.mission.unified_mission_engine import UnifiedMissionEngine
from backend.app.mission.coordinate_converter import CoordinateConverter

passed = 0


def check(name, ok):
    global passed
    print("PASSED:" if ok else "FAILED:", name)
    if not ok:
        sys.exit(1)
    passed += 1


def run(approve, fail=((4, 1.0),), restore=False):
    engine = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        reference_altitude=488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )
    original = engine.step
    pending = list(fail)
    start = [None]
    frozen = {}

    def step(dt=0.1):
        original(dt)
        if engine.phase == "EXPLORATION" and start[0] is None:
            start[0] = engine.sim.simulation_time
        if pending and start[0] is not None:
            drone, after = pending[0]
            if engine.sim.simulation_time - start[0] >= after:
                engine.sim.inject_failure(drone)
                s = engine.sim.states[drone]
                frozen[drone] = (s.north, s.east, s.altitude)
                pending.pop(0)

    engine.step = step
    mission = AutonomousExplorationMission(engine, approve_recovery=approve)
    first = mission.executor
    return engine, mission, first, mission.run(), frozen


# 1. No approver: the mission stays stopped
engine, mission, first, r, _ = run(None)
check("No approver keeps the mission aborted",
      r["mission_status"] == "ABORTED" and not r["recoveries"])

# 2. Approver says no
engine, mission, first, r, _ = run(lambda report: False)
check("Refused approval keeps the mission aborted",
      r["mission_status"] == "ABORTED"
      and r["recoveries"][0]["verified"]
      and not r["recoveries"][0]["approved"]
      and mission.executor is first)

# 3. Approved recovery
engine, mission, first, r, frozen = run(lambda report: True)
rec = r["recoveries"][0]
check("Failure detected and reviewed", rec["newly_failed"] == [4])
check("Old executor stays latched",
      first.runtime_monitor.latched and mission.executor is not first)
check("Mission finishes after recovery", r["mission_status"] == "COMPLETED")
moves = rec["reassignments"]
check("Unfinished target accounted for",
      len(moves) == len(rec["unfinished_targets"]) > 0
      and all(m["to"] != 4 for m in moves))
s = engine.sim.states[4]
check("Failed drone never moved",
      (s.north, s.east, s.altitude) == frozen[4])
check("Healthy drones kept exploring",
      mission.executor.stats["distance_travelled_m"] > 0)
safety = mission.executor.runtime_monitor.metrics()
check("All 45 pairs still checked",
      safety["pairs_checked"] == 45 * safety["safety_checks"] > 0)
check("Separation at least 5 m", r["minimum_separation_m"] >= 5.0)
check("No false full-swarm landing claim",
      r["healthy_landing_verified"] and not r["landing_verified"])

summary = {
    "reassignments": moves,
    "coverage_gain_cells": r["coverage_gain_cells"],
    "distance_m": round(r["total_distance_m"], 3),
    "min_separation_m": round(r["minimum_separation_m"], 3),
    "termination": r["termination_reason"],
}

# 4. Two failures
engine, mission, first, r, _ = run(lambda report: True, ((4, 1.0), (2, 16.0)))
check("Second failure handled safely",
      r["minimum_separation_m"] >= 5.0
      and r["mission_status"] in ("COMPLETED", "ABORTED"))
second = {"status": r["mission_status"], "isolated": r["isolated_drones"],
          "recoveries": len(r["recoveries"])}

# 5. The replacement really flies the inherited target
engine, mission, first, r, _ = run(lambda report: True, ((2, 1.0),))
move = r["recoveries"][0]["reassignments"][0]
check("Replacement drone flew the inherited route",
      move["to"] is not None and any(
          e["event"] == "EXPLORATION_TASK_COMPLETED"
          and e["details"]["drone_id"] == move["to"]
          and abs(e["details"]["distance_m"] - move["distance_m"]) < 1e-6
          for e in engine.events))

# 6. Failure while holding between cycles
engine = UnifiedMissionEngine(
    CoordinateConverter(47.3979709, 8.5461636), reference_altitude=488.218,
    continuous_mode=True, autonomous_exploration=True)
original = engine.step


def step(dt=0.1):
    original(dt)
    if not engine.sim.states[2].failed and any(
        e["event"] == "EXPLORATION_CYCLE_FINISHED" for e in engine.events
    ):
        engine.sim.inject_failure(2)


engine.step = step
mission = AutonomousExplorationMission(engine, approve_recovery=lambda x: True)
r = mission.run()
check("Failure between cycles recovered",
      r["mission_status"] == "COMPLETED" and r["isolated_drones"] == [2])

print(f"\nALL {passed} RECOVERY TESTS PASSED (lightweight simulator)")
print("SINGLE FAILURE:", summary)
print("TWO FAILURES:", second)
