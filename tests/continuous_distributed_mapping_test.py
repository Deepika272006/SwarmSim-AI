import json
import time
import math

from pathlib import Path

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.mapping.continuous_distributed_mapper import (
    ContinuousDistributedMapper
)


started = time.monotonic()

engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218
)

mapper = ContinuousDistributedMapper(
    engine.sim,
    engine.mappers,
    movement_threshold=2.0,
    scan_interval=1.0
)

results = []
history = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def update(label):

    result = mapper.update()

    history.append({
        "label": label,
        **result
    })

    print(
        f"{label} | "
        f"Time: {engine.sim.simulation_time:.2f}s | "
        f"Scans: {result['integrated']} | "
        f"Stationary: {result['stationary']} | "
        f"Unavailable: {result['unavailable']} | "
        f"New observations: {result['new_observations']}"
    )

    return result


def advance(seconds):

    for _ in range(round(seconds / 0.1)):

        engine.step(0.1)


print("=" * 60)
print("SWARMSIM AI - CONTINUOUS DISTRIBUTED MAPPING")
print("=" * 60)


# TEST 1: GROUNDED SCAN PROTECTION

result = update("GROUNDED")

assert result["integrated"] == 0
assert result["not_airborne"] == 10

passed("Grounded drone scan protection")


# TEST 2: INITIAL AIRBORNE SCANNING

engine.preflight()
engine.takeoff()

result = update("INITIAL_AIRBORNE_SCAN")

assert result["integrated"] == 10
assert result["total_rays"] == 720
assert result["new_observations"] > 0

initial_observations = result["new_observations"]

passed("Initial ten-drone airborne scanning")


# TEST 3: DUPLICATE STATIONARY SCAN PREVENTION

result = update("IMMEDIATE_REPEAT")

assert result["integrated"] == 0
assert result["stationary"] == 10

passed("Immediate stationary scan suppression")


# TEST 4: STATIONARY SCAN AFTER INTERVAL

advance(2.0)

result = update("STATIONARY_AFTER_INTERVAL")

assert result["integrated"] == 0
assert result["stationary"] == 10

passed("Stationary scan suppression after interval")


# TEST 5: MOVEMENT BELOW THRESHOLD

# Move D04 north along a short, clear corridor.

drone_id = 4

state = engine.sim.states[drone_id]

start_north = state.north
start_east = state.east

engine.sim.goto(
    drone_id,
    start_north + 1.0,
    start_east,
    10.0
)

advance(0.5)

result = update("ONE_METRE_MOVEMENT")

assert result["integrated"] == 0
assert result["stationary"] == 10

passed("Movement below threshold rejected")


# TEST 6: MOVEMENT REACHES SCAN THRESHOLD

engine.sim.goto(
    drone_id,
    start_north + 2.0,
    start_east,
    10.0
)

advance(0.5)

result = update("TWO_METRE_MOVEMENT")

assert result["integrated"] == 1
assert result["reports"][0]["drone_id"] == 4
assert result["total_rays"] == 72

assert mapper.scan_counts[4] == 2

passed("Movement-triggered distributed scan")


# TEST 7: SIMULATION-TIME RATE LIMIT

# Use a separate controller with a smaller movement
# threshold to isolate the scan interval behaviour.

rate_mapper = ContinuousDistributedMapper(
    engine.sim,
    engine.mappers,
    movement_threshold=0.5,
    scan_interval=1.0
)

result = rate_mapper.update()

assert result["integrated"] == 10

state = engine.sim.states[4]

engine.sim.goto(
    4,
    state.north + 1.0,
    state.east,
    10.0
)

advance(0.5)

result = rate_mapper.update()

assert result["integrated"] == 0
assert result["rate_limited"] == 1

advance(0.5)

result = rate_mapper.update()

assert result["integrated"] == 1

passed("Simulation-time scan interval enforcement")


# TEST 8: FAILED DRONE EXCLUSION

engine.sim.inject_failure(6)

engine.step(0.1)

result = update("DRONE_FAILURE")

assert result["unavailable"] == 1

assert all(
    report["drone_id"] != 6
    for report in result["reports"]
)

passed("Failed drone excluded from scanning")


# TEST 9: RESTORED STATIONARY DRONE

engine.sim.restore(6)

engine.step(0.1)

result = update("DRONE_RESTORED")

assert result["unavailable"] == 0

assert all(
    report["drone_id"] != 6
    for report in result["reports"]
)

passed("Restored stationary drone avoids redundant scan")


# TEST 10: RESTORED DRONE MOVEMENT

# D06 moves east, away from the initial formation.

state = engine.sim.states[6]

engine.sim.goto(
    6,
    state.north,
    state.east + 2.0,
    10.0
)

advance(1.0)

result = update("RESTORED_DRONE_MOVEMENT")

assert any(
    report["drone_id"] == 6
    for report in result["reports"]
)

assert mapper.scan_counts[6] == 2

passed("Restored drone resumes mapping after movement")


# TEST 11: LANDING SCAN PROTECTION

engine.sim.land(4)

result = update("LANDING_DRONE")

assert result["not_airborne"] == 1

assert all(
    report["drone_id"] != 4
    for report in result["reports"]
)

passed("Landing drone scan protection")


# TEST 12: FINAL LANDING AND SAFETY

engine.land()

result = update("MISSION_COMPLETED")

assert result["integrated"] == 0
assert result["not_airborne"] == 10

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

assert engine.minimum_observed_separation >= 5.0

passed("Final landing and separation validation")


# TEST 13: SCAN ACCOUNTING

metrics = mapper.metrics()

assert metrics["integrated"] == sum(
    metrics["scans_per_drone"].values()
)

assert metrics["total_rays"] == (
    metrics["integrated"] * 72
)

assert metrics["new_observations"] > (
    initial_observations
)

assert len(mapper.events) == metrics["integrated"]

passed("Continuous mapping statistics consistency")


# GENERATE REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "tests_passed": len(results),
    "mission_status": engine.phase,
    "continuous_mapping": metrics,
    "rate_limit_mapping": rate_mapper.metrics(),
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "simulation_time_s":
        engine.sim.simulation_time,
    "execution_time_s":
        time.monotonic() - started,
    "history": history,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/continuous_distributed_mapping_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL THIRTEEN CONTINUOUS MAPPING TESTS PASSED")
print("=" * 60)

print("Mission status:", engine.phase)
print("Total adaptive scans:", metrics["integrated"])
print("Total LiDAR rays:", metrics["total_rays"])
print("Total obstacle hits:", metrics["total_hits"])
print("New observations:", metrics["new_observations"])
print("Stationary scans skipped:", metrics["stationary"])
print("Unavailable scans skipped:", metrics["unavailable"])
print("Scans per drone:", metrics["scans_per_drone"])
print("Minimum separation:", engine.minimum_observed_separation)
print("Simulation time:", engine.sim.simulation_time)
print("Execution time:", report["execution_time_s"])
print("Report: data/continuous_distributed_mapping_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
