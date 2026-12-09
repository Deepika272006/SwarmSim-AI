import json
import time
import math

from pathlib import Path
from itertools import combinations

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.exploration.adaptive_exploration_controller import (
    AdaptiveExplorationController
)


started = time.monotonic()

results = []

engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True
)

controller = AdaptiveExplorationController(
    engine,
    replan_interval=5.0
)


def passed(name):

    results.append(name)

    print("PASSED:", name)


def advance(seconds):

    for _ in range(round(seconds / 0.1)):

        engine.step(0.1)

        assert math.isclose(
            engine.sim.simulation_time,
            engine.network.clock,
            rel_tol=0,
            abs_tol=1e-9
        )


def allocation(result):

    return result["plan"]["allocation"]


def show(result):

    plan = result["plan"]

    print(
        f"Plan {plan['plan_id']} | "
        f"Time: {plan['simulation_time_s']:.2f}s | "
        f"Reason: {plan['reason']} | "
        f"Assignments: "
        f"{len(plan['allocation']['assignments'])}"
    )


print("=" * 60)
print("SWARMSIM AI - ADAPTIVE EXPLORATION CONTROLLER")
print("=" * 60)


# TEST 1: INACTIVE MISSION PROTECTION

result = controller.tick()

assert result["status"] == (
    "EXPLORATION_INACTIVE"
)

passed("Grounded exploration protection")


# TEST 2: MAPPING PHASE PROTECTION

engine.preflight()
engine.takeoff()

advance(0.1)

assert controller.tick()["status"] == (
    "EXPLORATION_INACTIVE"
)

passed("Mission phase protection")


# TEST 3: INITIAL AUTONOMOUS PLAN

engine.transition("EXPLORATION")

initial = controller.tick()

assert initial["status"] == "PLAN_UPDATED"

assert initial["plan"]["reason"] == (
    "INITIAL_PLAN"
)

assert allocation(initial)[
    "eligible_drones"
] == [1, 2, 3, 4, 5]

assert allocation(initial)["assignments"]

show(initial)

passed("Automatic initial exploration plan")


# TEST 4: UNCHANGED PLAN SUPPRESSION

repeat = controller.tick()

assert repeat["status"] == "PLAN_UNCHANGED"

assert controller.stats[
    "planning_cycles"
] == 1

passed("Unnecessary replanning suppression")


# TEST 5: MAP UPDATE RATE LIMITING

advance(1.0)

result = controller.tick()

assert result["status"] == (
    "REPLAN_DEFERRED"
)

assert controller.stats[
    "planning_cycles"
] == 1

passed("Map-triggered replanning rate limit")


# TEST 6: ADAPTIVE MAP REPLANNING

advance(4.1)

updated = controller.tick()

assert updated["status"] == "PLAN_UPDATED"

assert updated["plan"]["reason"] == (
    "MAP_EVIDENCE_CHANGED"
)

assert updated["plan"]["plan_id"] == 2

show(updated)

passed("Automatic replanning after map exchange")


# TEST 7: IMMEDIATE FAILURE REPLANNING

engine.sim.inject_failure(4)

advance(0.1)

recovery = controller.tick()

assert recovery["status"] == "PLAN_UPDATED"

assert recovery["plan"]["reason"] == (
    "HEALTH_OR_ROLE_CHANGED"
)

assert allocation(recovery)[
    "eligible_drones"
] == [1, 2, 3, 5, 10]

assert all(
    a["drone_id"] != 4
    for a in allocation(
        recovery
    )["assignments"]
)

show(recovery)

passed("Immediate failure-aware exploration replanning")


# TEST 8: RECOVERY STABILIZATION

engine.sim.restore(4)

advance(0.1)

stabilizing = controller.tick()

assert stabilizing["status"] == (
    "PLAN_UPDATED"
)

assert allocation(stabilizing)[
    "excluded_drones"
][4] == "RECOVERY_STABILIZATION"

assert 10 in allocation(stabilizing)[
    "eligible_drones"
]

show(stabilizing)

passed("Recovery stabilization-aware planning")


# TEST 9: AUTOMATIC REINTEGRATION

advance(10.1)

restored = controller.tick()

assert restored["status"] == "PLAN_UPDATED"

assert allocation(restored)[
    "eligible_drones"
] == [1, 2, 3, 4, 5]

assert allocation(restored)[
    "excluded_drones"
][10] == "PROTECTED_ROLE"

show(restored)

passed("Automatic reintegration-aware planning")


# TEST 10: ASSIGNMENT SPATIAL CONSTRAINTS

for result in (
    initial,
    updated,
    recovery,
    stabilizing,
    restored
):

    assignments = allocation(
        result
    )["assignments"]

    ids = [
        a["drone_id"]
        for a in assignments
    ]

    keys = [
        a["target_key"]
        for a in assignments
    ]

    assert len(ids) == len(set(ids))

    assert len(keys) == len(set(keys))

    for a, b in combinations(
        assignments, 2
    ):

        assert math.hypot(
            a["north"] - b["north"],
            a["east"] - b["east"]
        ) >= 8.0

passed("Spatial constraints across replanning cycles")


# TEST 11: PLAN STATE ISOLATION

external = controller.tick()

external["plan"][
    "allocation"
]["assignments"].clear()

assert controller.current_plan[
    "allocation"
]["assignments"]

passed("Internal plan state protection")


# TEST 12: NO UNVALIDATED MOVEMENT

for state in engine.sim.states.values():

    assert abs(
        state.north - state.target_north
    ) < 1e-9

    assert abs(
        state.east - state.target_east
    ) < 1e-9

assert engine.minimum_observed_separation >= 5.0

passed("Decision controller does not execute trajectories")


# TEST 13: MISSION COMPLETION PROTECTION

engine.land()

result = controller.tick()

assert result["status"] == (
    "EXPLORATION_INACTIVE"
)

assert controller.current_plan is None

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

passed("Exploration shutdown after mission completion")


# TEST 14: FINAL METRICS

metrics = controller.metrics()

assert metrics["initial_plans"] == 1
assert metrics["map_replans"] == 1
assert metrics["health_replans"] == 3
assert metrics["planning_cycles"] == 5

assert len(metrics["events"]) == 5

assert math.isclose(
    engine.sim.simulation_time,
    engine.network.clock,
    rel_tol=0,
    abs_tol=1e-9
)

passed("Adaptive decision metrics and clock consistency")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "controller": metrics,
    "initial_plan": initial,
    "updated_plan": updated,
    "failure_plan": recovery,
    "stabilization_plan": stabilizing,
    "restored_plan": restored,
    "mission_status": engine.phase,
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "execution_time_s":
        time.monotonic() - started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/adaptive_exploration_controller_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL FOURTEEN ADAPTIVE CONTROLLER TESTS PASSED")
print("=" * 60)

print("Planning cycles:", metrics["planning_cycles"])
print("Initial plans:", metrics["initial_plans"])
print("Map replans:", metrics["map_replans"])
print("Health replans:", metrics["health_replans"])
print("Interval skips:", metrics["interval_skips"])
print("Unchanged skips:", metrics["unchanged_skips"])
print("Mission status:", engine.phase)
print("Minimum separation:", engine.minimum_observed_separation)
print("Execution time:", report["execution_time_s"])
print("Report: data/adaptive_exploration_controller_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
