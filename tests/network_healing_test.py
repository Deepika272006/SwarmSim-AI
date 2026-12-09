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


def run(fail=None, **options):
    engine = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        reference_altitude=488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )
    if fail:
        original = engine.step
        start = []

        def step(dt=0.1):
            original(dt)
            if engine.phase == "EXPLORATION":
                start.append(engine.sim.simulation_time)
                if (engine.sim.simulation_time - start[0] >= 1.0
                        and not engine.sim.states[fail].failed
                        and len(start) < 40):
                    engine.sim.inject_failure(fail)

        engine.step = step
    mission = AutonomousExplorationMission(engine, **options)
    return engine, mission, mission.run()


engine, mission, base = run()
check("No approver: no relay moves", base["network_healing"] == [])

engine, mission, r = run(approve_relay=lambda p: False)
check("Refused approval: no relay moves",
      all(not h["moves"] for h in r["network_healing"])
      and r["total_distance_m"] == base["total_distance_m"])

engine, mission, r = run(approve_relay=lambda p: True)
healing = r["network_healing"]
moves = [m for h in healing for m in h["moves"]]
check("Partition detected", len(healing[0]["partitions_before"]) > 1)
check("Relay flown to target", moves and all(m["arrived"] for m in moves))
check("Fewer partitions after healing",
      len(healing[0]["partitions_after"])
      < len(healing[0]["partitions_before"]))
check("Map sharing not reduced",
      all(h["completeness_after_percent"] >= h["completeness_before_percent"]
          for h in healing if h["moves"]))
safety = mission.executor.runtime_monitor.metrics()
check("All 45 pairs checked, no safety stop",
      safety["pairs_checked"] == 45 * safety["safety_checks"]
      and safety["emergency_holds"] == 0)
check("Separation at least 5 m", r["minimum_separation_m"] >= 5.0)
check("Mission completed and landed",
      r["mission_status"] == "COMPLETED" and r["landing_verified"])

engine, mission, f = run(
    fail=6, approve_relay=lambda p: True, approve_recovery=lambda p: True)
check("Relay drone failure: recovered and safe",
      f["mission_status"] == "COMPLETED" and f["isolated_drones"] == [6]
      and f["minimum_separation_m"] >= 5.0
      and all(m["drone_id"] != 6
              for h in f["network_healing"] for m in h["moves"]))

print(f"\nALL {passed} NETWORK HEALING TESTS PASSED (lightweight simulator)")
for name, result in (("NO HEALING", base), ("HEALING", r), ("D06 FAILED", f)):
    print(f"\n{name}: coverage gain {result['coverage_gain_cells']}, "
          f"distance {result['total_distance_m']:.1f} m, "
          f"duration {result['simulation_duration_s']:.1f} s")
    for h in result["network_healing"]:
        print(f"  partitions {len(h['partitions_before'])} -> "
              f"{len(h['partitions_after'])}, relays "
              f"{[m['drone_id'] for m in h['moves']]}, map completeness "
              f"{h['completeness_before_percent']:.1f}% -> "
              f"{h['completeness_after_percent']:.1f}%, "
              f"stopped: {h['stopped_because']}")
