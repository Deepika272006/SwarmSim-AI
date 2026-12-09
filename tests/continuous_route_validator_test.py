import json
import math
import time

from copy import deepcopy
from pathlib import Path

from backend.app.communication.distributed_map import (
    DistributedMap
)

from backend.app.exploration.distributed_safe_path_planner import (
    DistributedSafePathPlanner
)

from backend.app.exploration.continuous_route_validator import (
    ContinuousRouteValidator
)

from backend.app.mapping.virtual_environment import (
    VirtualEnvironment
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()

results = []

validator = ContinuousRouteValidator()

planner = DistributedSafePathPlanner()


def passed(name):

    results.append(name)

    print("PASSED:", name)


def make_route(points):

    waypoints = []

    path = []

    for north, east in points:

        row = math.floor(north + 50)
        col = math.floor(east + 50)

        path.append((row, col))

        waypoints.append({
            "north": north,
            "east": east,
            "altitude": 10.0,
            "row": row,
            "col": col
        })

    return {
        "status": "PATH_FOUND",
        "drone_id": 1,
        "path": path,
        "waypoints": waypoints
    }


print("=" * 60)
print("SWARMSIM AI - CONTINUOUS ROUTE VALIDATION")
print("=" * 60)


# TEST 1: DIRECT OBSTACLE INTERSECTION

rect = (4.0, 6.0, 4.0, 6.0)

distance = validator.segment_rectangle_distance(
    (0.0, 5.0),
    (10.0, 5.0),
    rect
)

assert distance == 0.0

passed("Continuous obstacle intersection detection")


# TEST 2: PARALLEL SEGMENT CLEARANCE

distance = validator.segment_rectangle_distance(
    (0.0, 8.0),
    (10.0, 8.0),
    rect
)

assert math.isclose(distance, 2.0)

passed("Exact parallel segment clearance")


# TEST 3: DIAGONAL CORNER DISTANCE

distance = validator.segment_rectangle_distance(
    (0.0, 0.0),
    (2.0, 2.0),
    rect
)

assert math.isclose(
    distance,
    math.sqrt(8)
)

passed("Exact obstacle corner clearance")


# TEST 4: ZERO-LENGTH SEGMENT

distance = validator.segment_rectangle_distance(
    (2.0, 5.0),
    (2.0, 5.0),
    rect
)

assert math.isclose(distance, 2.0)

passed("Stationary segment validation")


# CREATE SYNTHETIC MAP

local_map = DistributedMap(drone_id=1)

for row in range(60, 91):

    for col in range(60, 91):

        occupied = (
            73 <= row <= 77
            and 68 <= col <= 82
        )

        local_map.observe(
            row,
            col,
            occupied,
            0.8
        )

drone = {
    "drone_id": 1,
    "north": 15.5,
    "east": 15.5,
    "altitude": 10.0,
    "battery": 100.0,
    "available": True,
    "telemetry_fresh": True,
    "armed": True,
    "failed": False
}

target = {
    "drone_id": 1,
    "north": 35.5,
    "east": 35.5,
    "row": 85,
    "col": 85,
    "target_key": "R085C085"
}

route = planner.plan(
    local_map,
    drone,
    target
)

assert route["status"] == "PATH_FOUND"


# TEST 5: SAFE A* ROUTE

safe_result = validator.validate(
    local_map,
    drone,
    route
)

assert safe_result["status"] == (
    "CLEARANCE_PASSED"
)

assert safe_result[
    "continuous_clearance_verified"
]

passed("Continuous validation of obstacle-aware A* route")


# TEST 6: SAFE ENDPOINTS BUT UNSAFE SEGMENT

shortcut = make_route([
    (15.5, 15.5),
    (35.5, 35.5)
])

result = validator.validate(
    local_map,
    drone,
    shortcut
)

assert result["reason"] == (
    "UNSAFE_CELL_CLEARANCE"
)

passed("Unsafe shortcut between safe endpoints")


# TEST 7: ACTUAL START CONNECTION

result = validator.validate(
    local_map,
    {
        **drone,
        "north": 35.5,
        "east": 35.5
    },
    route
)

assert result["reason"] == (
    "UNSAFE_CELL_CLEARANCE"
)

assert result["segment_index"] == 0

passed("Actual start-to-first-waypoint protection")


# TEST 8: UNKNOWN SPACE

unknown = make_route([
    (15.5, 15.5),
    (45.5, 15.5)
])

result = validator.validate(
    local_map,
    drone,
    unknown
)

assert result["reason"] == (
    "UNSAFE_CELL_CLEARANCE"
)

passed("Continuous unknown-space protection")


# TEST 9: GEOFENCE BUFFER

boundary = make_route([
    (15.5, 15.5),
    (15.5, 0.5)
])

result = validator.validate(
    local_map,
    drone,
    boundary
)

assert result["reason"] == (
    "GEOFENCE_CLEARANCE_FAILED"
)

passed("Continuous geofence clearance protection")


# TEST 10: ALTITUDE CONSISTENCY

invalid = deepcopy(route)

invalid["waypoints"][0]["altitude"] = 12.0

result = validator.validate(
    local_map,
    drone,
    invalid
)

assert result["reason"] == "ALTITUDE_MISMATCH"

passed("Constant-altitude trajectory protection")


# TEST 11: WAYPOINT COORDINATES

invalid = deepcopy(route)

invalid["waypoints"][0]["north"] += 1.0

result = validator.validate(
    local_map,
    drone,
    invalid
)

assert result["reason"] == (
    "WAYPOINT_COORDINATE_MISMATCH"
)

passed("Waypoint coordinate integrity")


# TEST 12: DRONE HEALTH

for changes in (
    {"battery": 20.0},
    {"failed": True},
    {"available": False},
    {"telemetry_fresh": False},
    {"stabilizing": True}
):

    result = validator.validate(
        local_map,
        {**drone, **changes},
        route
    )

    assert result["reason"] == (
        "DRONE_INELIGIBLE"
    )

passed("Continuous route health protection")


# TEST 13: NEW OBSTACLE EVIDENCE

row, col = route["path"][
    len(route["path"]) // 2
]

for _ in range(3):

    local_map.observe(
        row,
        col,
        True,
        0.9
    )

result = validator.validate(
    local_map,
    drone,
    route
)

assert result["reason"] == (
    "UNSAFE_CELL_CLEARANCE"
)

passed("Route invalidation after new obstacle evidence")


# TEST 14: SIMULATOR GROUND-TRUTH SAFETY

free_map = DistributedMap(drone_id=1)

for row in range(75, 106):

    for col in range(60, 81):

        free_map.observe(
            row, col, False, 0.8
        )

test_drone = {
    **drone,
    "north": 30.5,
    "east": 20.5
}

test_route = make_route([
    (30.5, 20.5),
    (50.5, 20.5)
])

local_only = validator.validate(
    free_map,
    test_drone,
    test_route
)

assert local_only["status"] == (
    "CLEARANCE_PASSED"
)

result = validator.validate(
    free_map,
    test_drone,
    test_route,
    VirtualEnvironment()
)

assert result["reason"] == (
    "ENVIRONMENT_OBSTACLE_CLEARANCE"
)

assert result["obstacle"] == "BUILDING_01"

passed("Independent simulator obstacle protection")


# TEST 15: AUTONOMOUS ROUTE VALIDATION

engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True,
    autonomous_exploration=True
)

engine.preflight()
engine.takeoff()
engine.step(0.1)

engine.transition("EXPLORATION")
engine.step(0.1)

plan = engine.get_exploration_plan()

drones = {
    d["drone_id"]: d
    for d in engine.exploration_controller.get_drones()
}

checks = []

print("\nCONTINUOUS AUTONOMOUS ROUTE CHECKS")

for assignment in plan["allocation"]["assignments"]:

    drone_id = assignment["drone_id"]

    route = planner.plan(
        engine.maps[drone_id],
        drones[drone_id],
        assignment
    )

    result = validator.validate(
        engine.maps[drone_id],
        drones[drone_id],
        route,
        engine.environment
    )

    checks.append({
        "drone_id": drone_id,
        "route": route,
        "validation": result
    })

    print(
        f"D{drone_id:02d} | "
        f"{result['status']} | "
        f"{result.get('reason', 'SAFE')}"
    )

approved = [
    item for item in checks
    if item["validation"]["status"]
    == "CLEARANCE_PASSED"
]

assert len(checks) == 5

assert len(approved) > 0

passed("Continuous validation of autonomous exploration routes")


# TEST 16: EXECUTION PROTECTION

assert all(
    not item["validation"]["execution_approved"]
    for item in checks
)

for state in engine.sim.states.values():

    assert abs(
        state.north-state.target_north
    ) < 1e-9

    assert abs(
        state.east-state.target_east
    ) < 1e-9

passed("No movement before multi-drone safety approval")


# TEST 17: SAFE MISSION COMPLETION

engine.land()

assert engine.phase == "COMPLETED"

assert engine.minimum_observed_separation >= 5.0

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

passed("Safe mission completion")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "synthetic_validation": safe_result,
    "autonomous_route_checks": checks,
    "approved_routes": len(approved),
    "rejected_routes": len(checks)-len(approved),
    "validator_metrics": validator.metrics(),
    "mission_status": engine.phase,
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "execution_time_s":
        time.monotonic()-started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/continuous_route_validator_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL SEVENTEEN CONTINUOUS ROUTE TESTS PASSED")
print("=" * 60)

print("Autonomous routes evaluated:", len(checks))
print("Clearance approved:", len(approved))
print("Clearance rejected:", len(checks)-len(approved))
print("Validator metrics:", validator.metrics())
print("Mission status:", engine.phase)
print("Minimum separation:", engine.minimum_observed_separation)
print("Execution time:", report["execution_time_s"])
print("Report: data/continuous_route_validator_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
