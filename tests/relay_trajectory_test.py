import json
import math

from pathlib import Path
from types import SimpleNamespace

from backend.app.communication.relay_trajectory import (
    RelayTrajectoryValidator
)

from backend.app.communication.relay_planner import (
    RelayPlanner
)


def node(north, east, altitude=10.0):

    return SimpleNamespace(
        north=north,
        east=east,
        altitude=altitude,
        battery=100.0,
        armed=True,
        failed=False
    )


def target(north, east, altitude=10.0):

    return {
        "north": north,
        "east": east,
        "altitude": altitude
    }


validator = RelayTrajectoryValidator(
    minimum_separation=5.0
)

results = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


print("=" * 60)
print("SWARMSIM AI - RELAY TRAJECTORY TEST")
print("=" * 60)


# TEST 1: SAFE TRAJECTORY

states = {
    1: node(0, 10),
    2: node(10, 20)
}

result = validator.validate(
    1, target(20, 10), states
)

assert result["approved"]

assert math.isclose(
    result["minimum_separation_m"], 10.0
)

passed("Safe straight-line trajectory")


# TEST 2: MID-PATH COLLISION

states = {
    1: node(0, 10),
    2: node(10, 10)
}

result = validator.validate(
    1, target(20, 10), states
)

assert not result["approved"]

assert result["reason"] == (
    "SEPARATION_VIOLATION"
)

assert result["minimum_separation_m"] == 0

passed("Mid-path collision rejection")


# TEST 3: UNSAFE DESTINATION

states = {
    1: node(0, 10),
    2: node(20, 12)
}

result = validator.validate(
    1, target(20, 10), states
)

assert not result["approved"]

assert result["minimum_separation_m"] == 2.0

passed("Unsafe destination rejection")


# TEST 4: EXACT SEPARATION BOUNDARY

states = {
    1: node(0, 10),
    2: node(10, 15)
}

result = validator.validate(
    1, target(20, 10), states
)

assert result["approved"]

assert result["minimum_separation_m"] == 5.0

passed("Five-metre separation boundary")


# TEST 5: GEOFENCE VIOLATION

result = validator.validate(
    1, target(120, 10), states
)

assert not result["approved"]
assert result["reason"] == "INVALID_TARGET"

passed("Geofence violation rejection")


# TEST 6: ALTITUDE CHANGE

result = validator.validate(
    1, target(20, 10, 15), states
)

assert not result["approved"]

assert result["reason"] == (
    "ALTITUDE_CHANGE_UNSUPPORTED"
)

passed("Unsupported altitude change rejection")


# TEST 7: FAILED RELAY

states[1].failed = True

result = validator.validate(
    1, target(20, 10), states
)

assert not result["approved"]
assert result["reason"] == "RELAY_UNAVAILABLE"

states[1].failed = False

passed("Failed relay rejection")


# TEST 8: NON-FINITE COORDINATES

result = validator.validate(
    1, target(float("nan"), 10), states
)

assert not result["approved"]
assert result["reason"] == "INVALID_TARGET"

passed("Invalid coordinate rejection")


# TEST 9: FAILED PEER REMAINS OBSTACLE

states = {
    1: node(0, 10),
    2: node(10, 10)
}

states[2].failed = True

result = validator.validate(
    1, target(20, 10), states
)

assert not result["approved"]

passed("Failed peer collision protection")


# TEST 10: ZERO-LENGTH MOVEMENT

states = {
    1: node(0, 10),
    2: node(10, 10)
}

result = validator.validate(
    1, target(0, 10), states
)

assert result["approved"]
assert result["travel_distance_m"] == 0

passed("Stationary trajectory validation")


# TEST 11: RELAY PLANNER INTEGRATION

states = {
    1: node(0, 10),
    2: node(0, 20),
    3: node(25, 10),
    4: node(25, 20),
    5: node(0, 30)
}

planner = RelayPlanner()

plan = planner.plan(
    states,
    eligible_ids={5}
)

assert plan["status"] == "RELAY_PLAN_FOUND"

candidates = [
    plan["selected_relay"],
    *plan["alternatives"]
]

approved = []

for candidate in candidates:

    validation = validator.validate(
        candidate["drone_id"],
        candidate["target"],
        states
    )

    if validation["approved"]:

        approved.append({
            "candidate": candidate,
            "validation": validation
        })

assert approved, "No safe shortlisted relay trajectory"

selected = approved[0]

print(
    "Selected safe relay:",
    selected["candidate"]["drone_id"]
)

print(
    "Safe target:",
    selected["candidate"]["target"]
)

print(
    "Continuous minimum separation:",
    selected["validation"]["minimum_separation_m"]
)

print(
    "Travel distance:",
    selected["validation"]["travel_distance_m"]
)

passed("Relay planner and trajectory integration")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "candidates_checked": len(candidates),
    "safe_candidates": len(approved),
    "selected_safe_relay": selected,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/relay_trajectory_report.json"
).write_text(
    json.dumps(report, indent=2, allow_nan=False)
)

print("\n" + "=" * 60)
print("ALL ELEVEN RELAY TRAJECTORY TESTS PASSED")
print("=" * 60)

print("Candidates checked:", len(candidates))
print("Safe candidates:", len(approved))

print("Report: data/relay_trajectory_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
