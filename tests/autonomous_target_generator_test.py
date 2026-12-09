import json
import math
import time
import numpy as np

from pathlib import Path
from itertools import combinations

from backend.app.communication.distributed_map import (
    DistributedMap
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)

from backend.app.exploration.autonomous_target_generator import (
    AutonomousTargetGenerator
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()

results = []

planner = AutonomousTargetGenerator(
    min_spacing=8.0,
    min_cluster_size=3,
    max_targets=10
)


def passed(name):

    results.append(name)

    print("PASSED:", name)


def drone_info(
    drone_id,
    north=20.5,
    east=20.5,
    battery=100.0,
    available=True,
    telemetry_fresh=True
):

    return {
        "drone_id": drone_id,
        "north": north,
        "east": east,
        "battery": battery,
        "available": available,
        "telemetry_fresh": telemetry_fresh
    }


print("=" * 60)
print("SWARMSIM AI - AUTONOMOUS TARGET GENERATION")
print("=" * 60)


# TEST 1: EMPTY MAP

local_map = DistributedMap(1)

result = planner.plan(
    local_map,
    drone_info(1)
)

assert result["status"] == "NO_FRONTIER_TARGETS"
assert result["selected_target"] is None

passed("Empty map handled without unsafe targets")


# TEST 2: SYNTHETIC EXPLORATION REGION

for row in range(60, 81):

    for col in range(60, 81):

        local_map.observe(
            row,
            col,
            occupied=False,
            confidence=0.8
        )

result = planner.plan(
    local_map,
    drone_info(1)
)

assert result["status"] == "TARGETS_AVAILABLE"
assert result["frontier_cells"] == 80
assert result["frontier_clusters"] == 1
assert result["generated_targets"] > 0

passed("Automatic frontier clustering")


# TEST 3: TARGET VALIDITY

adapter = DistributedMapAdapter(
    local_map
)

for target in result["targets"]:

    assert -20 <= target["north"] <= 100
    assert 0 <= target["east"] <= 150

    assert adapter.get_probability(
        target["north"],
        target["east"]
    ) <= 0.3

    assert target["information_gain_bits"] > 0

passed("Known-free and geofence-compliant targets")


# TEST 4: TARGET SPACING

for a, b in combinations(
    result["targets"], 2
):

    distance = math.hypot(
        a["north"] - b["north"],
        a["east"] - b["east"]
    )

    assert distance >= 8.0 - 1e-9

passed("Minimum candidate spacing")


# TEST 5: UTILITY RANKING

utilities = [
    target["utility"]
    for target in result["targets"]
]

assert utilities == sorted(
    utilities,
    reverse=True
)

assert result["selected_target"] == (
    result["targets"][0]
)

assert all(
    0 <= utility <= 1
    for utility in utilities
)

passed("Information gain and utility ranking")


# TEST 6: DETERMINISTIC TARGET GENERATION

repeat = planner.plan(
    local_map,
    drone_info(1)
)

assert repeat["targets"] == result["targets"]

passed("Deterministic exploration decisions")


# TEST 7: CONFLICTING EVIDENCE

p = np.full((5, 5), 0.8)

observed = np.ones(
    (5, 5),
    dtype=bool
)

p[2, 2] = 0.2
p[2, 3] = 0.5

mask = planner.detect_unexplored_frontiers(
    p,
    observed
)

assert not mask[2, 2]

observed[2, 3] = False

mask = planner.detect_unexplored_frontiers(
    p,
    observed
)

assert mask[2, 2]

passed("True unexplored frontier discrimination")


# TEST 8: DRONE ELIGIBILITY

for drone in (
    drone_info(1, battery=20),
    drone_info(1, available=False),
    drone_info(1, telemetry_fresh=False),
    drone_info(1, battery=float("nan"))
):

    rejected = planner.plan(
        local_map,
        drone
    )

    assert rejected["status"] == (
        "DRONE_INELIGIBLE"
    )

    assert rejected["selected_target"] is None

passed("Battery and availability protection")


# TEST 9: INDEPENDENT LOCAL KNOWLEDGE

remote_map = DistributedMap(2)

remote_result = planner.plan(
    remote_map,
    drone_info(2)
)

assert remote_result["status"] == (
    "NO_FRONTIER_TARGETS"
)

assert result["generated_targets"] > 0

passed("Independent exploration knowledge")


# TEST 10: DISTRIBUTED EVIDENCE UPDATE

while True:

    payload = local_map.export_missing(
        remote_map.known_ids(),
        limit=250
    )

    remote_map.merge(payload)

    if payload["remaining"] == 0:
        break

remote_result = planner.plan(
    remote_map,
    drone_info(2)
)

assert remote_result["status"] == (
    "TARGETS_AVAILABLE"
)

assert [
    t["target_key"]
    for t in remote_result["targets"]
] == [
    t["target_key"]
    for t in result["targets"]
]

passed("Exploration adapts to received evidence")


# TEST 11: OUTSIDE GEOFENCE

outside = DistributedMap(3)

for row in range(10, 21):

    for col in range(10, 21):

        outside.observe(
            row,
            col,
            occupied=False,
            confidence=0.8
        )

outside_result = planner.plan(
    outside,
    drone_info(3)
)

assert outside_result["frontier_cells"] > 0

assert outside_result[
    "rejected_frontier_cells"
] > 0

assert outside_result["targets"] == []

passed("Out-of-geofence frontier rejection")


# TEST 12: MAP IDENTITY PROTECTION

try:

    planner.plan(
        local_map,
        drone_info(2)
    )

except ValueError:

    pass

else:

    raise AssertionError(
        "Incorrect local map accepted"
    )

passed("Drone map identity protection")


# TEST 13: SIMULATED AIRBORNE LIDAR MAPS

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

assert engine.continuous_mapper.metrics()[
    "integrated"
] == 10

plans = {}

for drone_id, state in engine.sim.states.items():

    drone = drone_info(
        drone_id,
        north=state.north,
        east=state.east,
        battery=state.battery,
        available=(
            state.armed
            and not state.failed
            and engine.sim.agents[drone_id].connected
        ),
        telemetry_fresh=(
            engine.sim.agents[drone_id].connected
        )
    )

    plan = planner.plan(
        engine.maps[drone_id],
        drone
    )

    plans[drone_id] = plan

    print(
        f"D{drone_id:02d} | "
        f"Frontiers: {plan['frontier_cells']} | "
        f"Clusters: {plan['frontier_clusters']} | "
        f"Targets: {plan['generated_targets']}"
    )

assert all(
    plan["status"] == "TARGETS_AVAILABLE"
    for plan in plans.values()
)

passed("Autonomous targets from ten airborne LiDAR maps")


# TEST 14: SIMULATED TARGET VALIDATION

for drone_id, plan in plans.items():

    grid = DistributedMapAdapter(
        engine.maps[drone_id]
    )

    for target in plan["targets"]:

        assert grid.get_probability(
            target["north"],
            target["east"]
        ) <= 0.3

        assert -20 <= target["north"] <= 100
        assert 0 <= target["east"] <= 150

        assert target["information_gain_bits"] > 0

    best = plan["selected_target"]

    print(
        f"D{drone_id:02d} SELECTED | "
        f"N: {best['north']:.1f} | "
        f"E: {best['east']:.1f} | "
        f"Gain: {best['information_gain_bits']:.2f} bits | "
        f"Utility: {best['utility']:.4f}"
    )

passed("Airborne local-map target validation")


# TEST 15: SAFE MISSION COMPLETION

# No exploration targets are executed yet.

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

passed("Mission completion without unvalidated movement")


# GENERATE REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "planner": planner.metrics(),
    "synthetic_plan": result,
    "airborne_plans": plans,
    "mission_status": engine.phase,
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "execution_time_s":
        time.monotonic() - started,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/autonomous_target_generator_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL FIFTEEN AUTONOMOUS TARGET TESTS PASSED")
print("=" * 60)

print("Drones evaluated:", len(plans))

print(
    "Total airborne frontier cells:",
    sum(p["frontier_cells"] for p in plans.values())
)

print(
    "Total candidate targets:",
    sum(p["generated_targets"] for p in plans.values())
)

print(
    "Drones with selected targets:",
    sum(
        p["selected_target"] is not None
        for p in plans.values()
    )
)

print("Planner metrics:", planner.metrics())
print("Mission status:", engine.phase)
print("Minimum separation:", engine.minimum_observed_separation)
print("Execution time:", report["execution_time_s"])
print("Report: data/autonomous_target_generator_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
