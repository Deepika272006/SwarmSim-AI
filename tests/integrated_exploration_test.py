import json
import math
import time

from pathlib import Path
from itertools import combinations

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)


started = time.monotonic()

results = []

converter = CoordinateConverter(
    47.3979709,
    8.5461636
)


def passed(name):

    results.append(name)

    print("PASSED:", name)


def make_engine(**kwargs):

    return UnifiedMissionEngine(
        converter,
        reference_altitude=488.218,
        **kwargs
    )


print("=" * 60)
print("SWARMSIM AI - INTEGRATED EXPLORATION")
print("=" * 60)


# TEST 1: LEGACY COMPATIBILITY

legacy = make_engine()

assert legacy.autonomous_exploration is False

assert legacy.exploration_controller is None

assert legacy.get_exploration_plan() is None

legacy.step(0.1)

passed("Legacy mission compatibility")


# TEST 2: CONTINUOUS MODE COMPATIBILITY

continuous = make_engine(
    continuous_mode=True
)

assert continuous.exploration_controller is None

continuous.step(0.1)

assert continuous.get_exploration_plan() is None

passed("Continuous mapping compatibility")


# TEST 3: INVALID CONFIGURATION

try:

    make_engine(
        autonomous_exploration=True
    )

except ValueError:

    pass

else:

    raise AssertionError(
        "Invalid exploration configuration accepted"
    )

passed("Exploration configuration protection")


# INITIALIZE AUTONOMOUS ENGINE

engine = make_engine(
    continuous_mode=True,
    autonomous_exploration=True,
    exploration_replan_interval=5.0
)


def advance(seconds):

    for _ in range(round(seconds / 0.1)):

        engine.step(0.1)

        assert math.isclose(
            engine.sim.simulation_time,
            engine.network.clock,
            rel_tol=0,
            abs_tol=1e-9
        )


def show_plan(plan):

    print(
        f"Plan {plan['plan_id']} | "
        f"Time: {plan['simulation_time_s']:.2f}s | "
        f"Reason: {plan['reason']} | "
        f"Assignments: "
        f"{len(plan['allocation']['assignments'])}"
    )


def validate_plan(plan):

    assignments = plan[
        "allocation"
    ]["assignments"]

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

    for assignment in assignments:

        drone_id = assignment["drone_id"]

        state = engine.sim.states[drone_id]

        assert not state.failed

        assert engine.sim.agents[
            drone_id
        ].role in ("SCOUT", "MAPPER")

        grid = DistributedMapAdapter(
            engine.maps[drone_id]
        )

        assert grid.get_probability(
            assignment["north"],
            assignment["east"]
        ) <= 0.3

        for peer_id, peer in engine.sim.states.items():

            if peer_id == drone_id:
                continue

            distance = math.hypot(
                assignment["north"] - peer.north,
                assignment["east"] - peer.east
            )

            assert distance >= 5.0

    for a, b in combinations(assignments, 2):

        assert math.hypot(
            a["north"] - b["north"],
            a["east"] - b["east"]
        ) >= 8.0


# TEST 4: GROUNDED PROTECTION

advance(0.1)

assert engine.get_exploration_plan() is None

assert engine.exploration_controller.stats[
    "planning_cycles"
] == 0

passed("Grounded autonomous planning protection")


# TEST 5: MAPPING PHASE

engine.preflight()
engine.takeoff()

advance(0.1)

assert engine.phase == "MAPPING"

assert engine.get_exploration_plan() is None

assert engine.continuous_mapper.metrics()[
    "integrated"
] == 10

passed("Continuous mapping before exploration")


# TEST 6: AUTOMATIC EXPLORATION

engine.transition("EXPLORATION")

advance(0.1)

initial = engine.get_exploration_plan()

assert initial is not None

assert initial["reason"] == "INITIAL_PLAN"

assert len(
    initial["allocation"]["assignments"]
) == 5

validate_plan(initial)

show_plan(initial)

passed("Engine-driven autonomous exploration")


# TEST 7: RATE LIMITING

advance(1.0)

assert engine.get_exploration_plan()[
    "plan_id"
] == initial["plan_id"]

passed("Automatic replanning rate limit")


# TEST 8: MAP-DRIVEN REPLANNING

advance(4.1)

updated = engine.get_exploration_plan()

assert updated["plan_id"] > initial["plan_id"]

assert updated["reason"] == (
    "MAP_EVIDENCE_CHANGED"
)

validate_plan(updated)

show_plan(updated)

passed("Engine-driven map adaptation")


# TEST 9: FAILURE RESPONSE

engine.sim.inject_failure(4)

advance(0.1)

failure = engine.get_exploration_plan()

assert failure["reason"] == (
    "HEALTH_OR_ROLE_CHANGED"
)

assert failure["allocation"][
    "eligible_drones"
] == [1, 2, 3, 5, 10]

assert all(
    a["drone_id"] != 4
    for a in failure["allocation"]["assignments"]
)

validate_plan(failure)

show_plan(failure)

passed("Automatic failure-aware replanning")


# TEST 10: RECOVERY PHASE

engine.transition("RECOVERY")

engine.sim.restore(4)

advance(0.1)

stabilization = engine.get_exploration_plan()

assert stabilization["allocation"][
    "excluded_drones"
][4] == "RECOVERY_STABILIZATION"

assert 10 in stabilization[
    "allocation"
]["eligible_drones"]

validate_plan(stabilization)

show_plan(stabilization)

passed("Automatic recovery stabilization")


# TEST 11: REINTEGRATION

advance(10.1)

engine.transition("EXPLORATION")

advance(0.1)

restored = engine.get_exploration_plan()

assert restored["allocation"][
    "eligible_drones"
] == [1, 2, 3, 4, 5]

assert engine.sim.agents[10].role == "RESERVE"

validate_plan(restored)

show_plan(restored)

passed("Automatic role reintegration")


# TEST 12: SNAPSHOT AND EVENT INTEGRATION

snapshot = engine.snapshot()

assert snapshot["autonomous_exploration"]

assert snapshot["exploration_plan"] == restored

events = [
    event
    for event in engine.events
    if event["event"] == "EXPLORATION_PLAN_UPDATED"
]

assert len(events) == (
    snapshot["exploration"]["planning_cycles"]
)

assert len(events) >= 5

passed("Unified exploration events and metrics")


# TEST 13: PLAN STATE ISOLATION

external = engine.get_exploration_plan()

external["allocation"]["assignments"].clear()

assert engine.get_exploration_plan()[
    "allocation"
]["assignments"]

passed("Mission plan state isolation")


# TEST 14: NO EXPLORATION MOVEMENT

for state in engine.sim.states.values():

    assert abs(
        state.north - state.target_north
    ) < 1e-9

    assert abs(
        state.east - state.target_east
    ) < 1e-9

assert engine.minimum_observed_separation >= 5.0

passed("No unvalidated exploration trajectories")


# TEST 15: LANDING AND COMPLETION

before_landing = (
    engine.exploration_controller.stats[
        "planning_cycles"
    ]
)

engine.land()

assert engine.phase == "COMPLETED"

assert engine.get_exploration_plan() is None

assert engine.exploration_controller.current_plan is None

assert engine.exploration_controller.stats[
    "planning_cycles"
] == before_landing

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

passed("Automatic exploration shutdown during landing")


# TEST 16: ABORT PROTECTION

abort_engine = make_engine(
    continuous_mode=True,
    autonomous_exploration=True
)

abort_engine.preflight()
abort_engine.takeoff()
abort_engine.step(0.1)

abort_engine.transition("EXPLORATION")
abort_engine.step(0.1)

assert abort_engine.get_exploration_plan() is not None

abort_engine.abort("CONTROLLED_TEST_ABORT")

assert abort_engine.phase == "ABORTED"

assert abort_engine.get_exploration_plan() is None

assert abort_engine.exploration_controller.current_plan is None

passed("Abort clears active exploration decisions")


# FINAL REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "initial_plan": initial,
    "updated_plan": updated,
    "failure_plan": failure,
    "stabilization_plan": stabilization,
    "restored_plan": restored,
    "exploration_events": events,
    "final_mission": engine.snapshot(),
    "abort_test": {
        "phase": abort_engine.phase,
        "landing_verified": False
    },
    "execution_time_s":
        time.monotonic() - started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/integrated_exploration_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

metrics = engine.exploration_controller.metrics()

print("\n" + "=" * 60)
print("ALL SIXTEEN INTEGRATED EXPLORATION TESTS PASSED")
print("=" * 60)

print("Planning cycles:", metrics["planning_cycles"])
print("Initial plans:", metrics["initial_plans"])
print("Map replans:", metrics["map_replans"])
print("Health replans:", metrics["health_replans"])
print("Interval skips:", metrics["interval_skips"])
print("Unchanged skips:", metrics["unchanged_skips"])
print("Exploration events:", len(events))
print("Mission status:", engine.phase)
print("Minimum separation:", engine.minimum_observed_separation)
print("Simulation time:", engine.sim.simulation_time)
print("Network time:", engine.network.clock)
print("Execution time:", report["execution_time_s"])
print("Report: data/integrated_exploration_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
