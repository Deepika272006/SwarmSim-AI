import json
import math
import time

from itertools import combinations
from pathlib import Path

from backend.app.exploration.distributed_task_allocator import (
    DistributedTaskAllocator
)

from backend.app.exploration.autonomous_target_generator import (
    AutonomousTargetGenerator
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()

results = []

allocator = DistributedTaskAllocator()

planner = AutonomousTargetGenerator()


def passed(name):

    results.append(name)

    print("PASSED:", name)


def get_drones(engine):

    drones = []

    for drone_id, state in sorted(
        engine.sim.states.items()
    ):

        agent = engine.sim.agents[drone_id]

        drones.append({
            "drone_id": drone_id,
            "role": agent.role,
            "north": state.north,
            "east": state.east,
            "altitude": state.altitude,
            "battery": state.battery,
            "armed": state.armed,
            "failed": state.failed,
            "available": (
                agent.connected
                and not state.failed
                and not state.landing
            ),
            "telemetry_fresh": agent.connected,
            "stabilizing": (
                agent.task
                == "RECOVERY_STABILIZATION"
            )
        })

    return drones


def get_plans(engine, drones):

    return {
        drone["drone_id"]: planner.plan(
            engine.maps[drone["drone_id"]],
            drone
        )
        for drone in drones
    }


def validate_assignments(
    engine,
    allocation,
    drones,
    plans
):

    assignments = allocation["assignments"]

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

    for a in assignments:

        drone_id = a["drone_id"]

        assert a["role"] in (
            "SCOUT",
            "MAPPER"
        )

        grid = DistributedMapAdapter(
            engine.maps[drone_id]
        )

        assert grid.get_probability(
            a["north"],
            a["east"]
        ) <= 0.3

        assert any(
            target["target_key"]
            == a["target_key"]
            for target in plans[
                drone_id
            ]["targets"]
        )

        for peer in drones:

            if peer["drone_id"] == drone_id:
                continue

            assert allocator.distance(
                a, peer
            ) >= 5.0

    for a, b in combinations(
        assignments, 2
    ):

        assert allocator.distance(
            a, b
        ) >= 8.0


print("=" * 60)
print("SWARMSIM AI - DISTRIBUTED TASK ALLOCATION")
print("=" * 60)


engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True
)

engine.preflight()
engine.takeoff()
engine.step(0.1)

drones = get_drones(engine)

plans = get_plans(
    engine,
    drones
)

assert len(plans) == 10

passed("Independent ten-drone exploration bids")


# TEST 2: ROLE-AWARE ALLOCATION

allocation = allocator.allocate(
    drones,
    plans
)

assert allocation["eligible_drones"] == [
    1, 2, 3, 4, 5
]

assert set(
    allocation["excluded_drones"]
) == {6, 7, 8, 9, 10}

assert all(
    reason == "PROTECTED_ROLE"
    for reason in allocation[
        "excluded_drones"
    ].values()
)

passed("Protected mission roles")


# TEST 3: EXPLORATION ASSIGNMENTS

assert allocation["status"] == (
    "TASKS_ALLOCATED"
)

assert len(
    allocation["assignments"]
) > 0

validate_assignments(
    engine,
    allocation,
    drones,
    plans
)

passed("Unique spatially separated local-map assignments")


# TEST 4: DETERMINISTIC ALLOCATION

repeat = allocator.allocate(
    list(reversed(drones)),
    plans
)

assert repeat == allocation

passed("Deterministic task allocation")


# TEST 5: EMPTY PLAN HANDLING

empty = allocator.allocate(
    drones,
    {}
)

assert empty["assignments"] == []

assert empty["status"] == (
    "NO_FEASIBLE_ASSIGNMENTS"
)

passed("Safe empty allocation handling")


# TEST 6: BATTERY PROTECTION

low_battery = [
    dict(drone)
    for drone in drones
]

low_battery[0]["battery"] = 20.0

battery_result = allocator.allocate(
    low_battery,
    plans
)

assert battery_result[
    "excluded_drones"
][1] == "LOW_OR_INVALID_BATTERY"

assert all(
    a["drone_id"] != 1
    for a in battery_result["assignments"]
)

passed("Low-battery exploration exclusion")


# TEST 7: STALE TELEMETRY

stale = [
    dict(drone)
    for drone in drones
]

stale[1]["telemetry_fresh"] = False

stale_result = allocator.allocate(
    stale,
    plans
)

assert stale_result[
    "excluded_drones"
][2] == "STALE_TELEMETRY"

passed("Stale telemetry exclusion")


# TEST 8: EXPLICIT TARGET CONFLICT

synthetic_drones = [
    dict(drones[0]),
    dict(drones[1])
]

synthetic_plans = {}

for drone_id in (1, 2):

    synthetic_plans[drone_id] = {
        "drone_id": drone_id,
        "status": "TARGETS_AVAILABLE",
        "targets": [{
            "drone_id": drone_id,
            "target_id": 1,
            "target_key": "R100C100",
            "row": 100,
            "col": 100,
            "north": 50.5,
            "east": 50.5,
            "utility": 0.9,
            "information_gain_bits": 200.0
        }]
    }

conflict = allocator.allocate(
    synthetic_drones,
    synthetic_plans
)

assert len(conflict["assignments"]) == 1

assert conflict[
    "assignments"
][0]["drone_id"] == 1

assert conflict[
    "rejection_reasons"
]["TARGET_ALREADY_OWNED"] == 1

passed("Duplicate target ownership prevention")


# TEST 9: SPATIAL TARGET CONFLICT

target = synthetic_plans[2]["targets"][0]

target["target_key"] = "R103C100"
target["row"] = 103
target["north"] = 53.5

conflict = allocator.allocate(
    synthetic_drones,
    synthetic_plans
)

assert len(conflict["assignments"]) == 1

assert conflict[
    "rejection_reasons"
]["TARGET_SPACING_CONFLICT"] == 1

passed("Spatial conflict prevention")


# TEST 10: STATIONARY PEER PROTECTION

target = synthetic_plans[1]["targets"][0]

target["north"] = synthetic_drones[1]["north"]
target["east"] = synthetic_drones[1]["east"]

peer_result = allocator.allocate(
    synthetic_drones,
    synthetic_plans
)

assert peer_result[
    "rejection_reasons"
]["PEER_POSITION_CONFLICT"] >= 1

assert all(
    a["drone_id"] != 1
    for a in peer_result["assignments"]
)

passed("Current peer position protection")


# TEST 11: D04 MAPPER FAILURE

engine.sim.inject_failure(4)

engine.step(0.1)

assert engine.sim.agents[10].role == "MAPPER"

failed_drones = get_drones(engine)

failed_plans = get_plans(
    engine,
    failed_drones
)

recovery = allocator.allocate(
    failed_drones,
    failed_plans
)

assert recovery[
    "excluded_drones"
][4] == "DRONE_FAILED"

assert 10 in recovery["eligible_drones"]

assert 4 not in recovery["eligible_drones"]

validate_assignments(
    engine,
    recovery,
    failed_drones,
    failed_plans
)

passed("Dynamic mapper replacement eligibility")


# TEST 12: RECOVERY STABILIZATION

engine.sim.restore(4)

engine.step(0.1)

stabilizing_drones = get_drones(engine)

stabilizing_plans = get_plans(
    engine,
    stabilizing_drones
)

stabilization = allocator.allocate(
    stabilizing_drones,
    stabilizing_plans
)

assert stabilization[
    "excluded_drones"
][4] == "RECOVERY_STABILIZATION"

assert 10 in stabilization[
    "eligible_drones"
]

passed("Recovered drone stabilization protection")


# TEST 13: ROLE REINTEGRATION

for _ in range(101):

    engine.step(0.1)

assert engine.sim.agents[10].role == "RESERVE"

restored_drones = get_drones(engine)

restored_plans = get_plans(
    engine,
    restored_drones
)

restored = allocator.allocate(
    restored_drones,
    restored_plans
)

assert restored["eligible_drones"] == [
    1, 2, 3, 4, 5
]

assert restored[
    "excluded_drones"
][10] == "PROTECTED_ROLE"

validate_assignments(
    engine,
    restored,
    restored_drones,
    restored_plans
)

passed("Automatic exploration eligibility reintegration")


# TEST 14: SAFE COMPLETION

engine.land()

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

assert engine.minimum_observed_separation >= 5.0

assert math.isclose(
    engine.sim.simulation_time,
    engine.network.clock,
    abs_tol=1e-9
)

passed("Safe completion without exploration movement")


# PRINT ALLOCATION RESULTS

print("\nINITIAL EXPLORATION ASSIGNMENTS")

for a in allocation["assignments"]:

    print(
        f"D{a['drone_id']:02d} | "
        f"{a['role']} | "
        f"{a['target_key']} | "
        f"N: {a['north']:.1f} | "
        f"E: {a['east']:.1f} | "
        f"Utility: {a['utility']:.4f}"
    )

distances = [
    allocator.distance(a, b)
    for a, b in combinations(
        allocation["assignments"], 2
    )
]

minimum_target_spacing = (
    min(distances)
    if distances
    else None
)

report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "initial_allocation": allocation,
    "failure_allocation": recovery,
    "stabilization_allocation": stabilization,
    "restored_allocation": restored,
    "minimum_target_spacing_m":
        minimum_target_spacing,
    "minimum_observed_separation_m":
        engine.minimum_observed_separation,
    "allocator_metrics": allocator.metrics(),
    "mission_status": engine.phase,
    "execution_time_s":
        time.monotonic() - started,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/distributed_task_allocator_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL FOURTEEN TASK ALLOCATION TESTS PASSED")
print("=" * 60)

print(
    "Eligible exploration drones:",
    allocation["eligible_drones"]
)

print(
    "Initial assignments:",
    len(allocation["assignments"])
)

print(
    "Standby drones:",
    allocation["standby_drones"]
)

print(
    "Minimum assigned target spacing:",
    minimum_target_spacing
)

print(
    "Total utility:",
    allocation["total_utility"]
)

print(
    "Rejection reasons:",
    allocation["rejection_reasons"]
)

print(
    "Failure recovery eligible drones:",
    recovery["eligible_drones"]
)

print(
    "Restored eligible drones:",
    restored["eligible_drones"]
)

print("Allocator metrics:", allocator.metrics())
print("Mission status:", engine.phase)
print("Execution time:", report["execution_time_s"])
print("Report: data/distributed_task_allocator_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
