import json
import math
import sys
from pathlib import Path

from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)
from backend.app.mission.unified_mission_engine import UnifiedMissionEngine
from backend.app.mission.coordinate_converter import CoordinateConverter

engine = UnifiedMissionEngine(
    CoordinateConverter(47.3979709, 8.5461636),
    reference_altitude=488.218,
    continuous_mode=True,
    autonomous_exploration=True
)

# Measure real movement independently of the mission's own report
moved = {d: 0.0 for d in engine.sim.states}
original_step = engine.step

def tracked_step(*args, **kwargs):
    before = {d: (s.north, s.east) for d, s in engine.sim.states.items()}
    value = original_step(*args, **kwargs)
    for d, s in engine.sim.states.items():
        moved[d] += math.dist(before[d], (s.north, s.east))
    return value

engine.step = tracked_step

mission = AutonomousExplorationMission(engine, max_cycles=3)
r = mission.run()

safety = r["executor_metrics"]["runtime_safety"]

checks = {
    "7 D05 participates and moves": (
        5 in r["participating_drones"]
        and moved[5] > 1.0
    ),
    "9 complete runtime safety verification": (
        safety["safety_checks"] > 0
        and safety["approved_steps"] == safety["safety_checks"]
        and safety["rejected_steps"] == 0
        and safety["pairs_checked"] == 45 * safety["safety_checks"]
        and safety["emergency_holds"] == 0
        and safety["abort_latched"] is False
        and safety["minimum_predicted_separation_m"] >= 5.0
    ),
    "1 mission COMPLETED": r["mission_status"] == "COMPLETED",
    "2 landing verified": r["landing_verified"] is True,
    "3 separation >= 5 m": r["minimum_separation_m"] >= 5.0,
    "4 two or more movement cycles": r["cycles_completed"] >= 2,
    "5 coverage gain > 1137": r["coverage_gain_cells"] > 1137,
    "6 distance > 67.455844 m": r["total_distance_m"] > 67.455845,
    "8 safety latch false": mission.executor.runtime_monitor.latched is False,
}

print("\nRESULTS")
for name, ok in sorted(checks.items()):
    print("PASS" if ok else "FAIL", "|", name)

for key in ("termination_reason", "cycles_completed", "coverage_gain_cells",
            "total_distance_m", "minimum_separation_m",
            "participating_drones"):
    print(f"{key}: {r[key]}")

print("D05 measured movement (m):", round(moved[5], 3))

print("\nCYCLES")
for c in r["cycles"]:
    print(c["cycle_id"], c["status"], c["reason"],
          "done:", c["completed_drones"], "deferred:", c["deferred_routes"])

print("\nEXECUTOR METRICS (for checks 7 and 9)")
print(json.dumps(r["executor_metrics"], indent=2, default=str))

Path("data").mkdir(exist_ok=True)
Path("data/exploration_mission_report.json").write_text(
    json.dumps({"checks": checks, "d05_moved_m": moved[5], "result": r},
               indent=2, default=str)
)

if not all(checks.values()):
    print("\nVERDICT: FAILED")
    sys.exit(1)

print("\nVERDICT: ALL 9 CHECKS PASSED")
