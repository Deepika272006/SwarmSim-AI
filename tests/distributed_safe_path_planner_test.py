import json
import math
import time

from pathlib import Path

from backend.app.communication.distributed_map import (
    DistributedMap
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)

from backend.app.exploration.distributed_safe_path_planner import (
    DistributedSafePathPlanner
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()

results = []

planner = DistributedSafePathPlanner()


def passed(name):

    results.append(name)

    print("PASSED:", name)


def make_drone(drone_id=1):

    return {
        "drone_id": drone_id,
        "north": 15.5,
        "east": 15.5,
        "altitude": 10.0,
        "battery": 100.0,
        "available": True,
        "telemetry_fresh": True,
        "armed": True,
        "failed": False
    }


def make_target(row, col, drone_id=1):

    return {
        "drone_id": drone_id,
        "row": row,
        "col": col,
        "north": row - 49.5,
        "east": col - 49.5,
        "target_key": f"R{row:03d}C{col:03d}"
    }


def validate_route(local_map, route):

    assert route["status"] == "PATH_FOUND"

    grid = DistributedMapAdapter(local_map)

    probabilities = grid.get_probability_map()

    safe = planner.validator.build_safe_map(
        probabilities,
        grid
    )

    path = route["path"]

    assert len(path) >= 2

    assert len(path) == len(route["waypoints"])

    for row, col in path:

        assert safe[row, col]

        assert probabilities[row, col] <= 0.3

        north, east = grid.grid_to_world(
            row, col
        )

        assert -20 <= north <= 100
        assert 0 <= east <= 150

    for first, second in zip(
        path,
        path[1:]
    ):

        dr = second[0] - first[0]
        dc = second[1] - first[1]

        assert max(abs(dr), abs(dc)) == 1

        if dr and dc:

            assert safe[
                first[0] + dr,
                first[1]
            ]

            assert safe[
                first[0],
                first[1] + dc
            ]

    assert route["target_shift_m"] <= 8.0

    assert route["execution_approved"] is False


print("=" * 60)
print("SWARMSIM AI - DISTRIBUTED SAFE PATH PLANNING")
print("=" * 60)


# TEST 1: UNKNOWN MAP PROTECTION

empty = DistributedMap(drone_id=1)

drone = make_drone()

target = make_target(85, 85)

result = planner.plan(
    empty,
    drone,
    target
)

assert result["status"] == "UNSAFE_START"

passed("Unknown map navigation rejection")


# CREATE SYNTHETIC ENVIRONMENT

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


# TEST 2: OBSTACLE-AWARE A* ROUTE

route = planner.plan(
    local_map,
    drone,
    target
)

validate_route(local_map, route)

assert route["target_shift_m"] == 0

direct_distance = math.hypot(
    target["north"] - drone["north"],
    target["east"] - drone["east"]
)

assert route["distance_m"] > direct_distance

passed("Obstacle-aware route generation")


# TEST 3: GRID CLEARANCE

assert route["grid_clearance"] == "PASSED"

assert route["clearance_m"] == 1.5

passed("Conservative obstacle clearance")


# TEST 4: FRONTIER TARGET SHIFT

frontier = make_target(90, 85)

shifted = planner.plan(
    local_map,
    drone,
    frontier
)

validate_route(local_map, shifted)

assert shifted["target_shift_m"] > 0

assert shifted["target_shift_m"] <= 8.0

passed("Safe observation position near frontier")


# TEST 5: OCCUPIED TARGET REJECTION

occupied_target = make_target(75, 75)

result = planner.plan(
    local_map,
    drone,
    occupied_target
)

assert result["status"] == (
    "TARGET_NOT_KNOWN_FREE"
)

passed("Occupied target rejection")


# TEST 6: UNKNOWN TARGET REJECTION

unknown_target = make_target(95, 95)

result = planner.plan(
    local_map,
    drone,
    unknown_target
)

assert result["status"] == (
    "TARGET_NOT_KNOWN_FREE"
)

passed("Unknown target rejection")


# TEST 7: GEOFENCE PROTECTION

outside = make_target(10, 80)

result = planner.plan(
    local_map,
    drone,
    outside
)

assert result["status"] == "INVALID_TARGET"

passed("Geofence target protection")


# TEST 8: COORDINATE IDENTITY

mismatch = dict(target)

mismatch["row"] += 1

result = planner.plan(
    local_map,
    drone,
    mismatch
)

assert result["status"] == (
    "TARGET_COORDINATE_MISMATCH"
)

passed("Target coordinate consistency")


# TEST 9: DRONE ELIGIBILITY

for changes in (
    {"battery": 20.0},
    {"failed": True},
    {"available": False},
    {"telemetry_fresh": False},
    {"armed": False}
):

    result = planner.plan(
        local_map,
        {**drone, **changes},
        target
    )

    assert result["status"] == (
        "DRONE_INELIGIBLE"
    )

passed("Drone health and airborne protection")


# TEST 10: INDEPENDENT MAP IDENTITY

try:

    planner.plan(
        DistributedMap(drone_id=2),
        drone,
        target
    )

except ValueError:

    pass

else:

    raise AssertionError(
        "Incorrect local map accepted"
    )

passed("Independent local map protection")


# TEST 11: DISCONNECTED FREE REGIONS

disconnected = DistributedMap(drone_id=1)

for row in range(60, 71):

    for col in range(60, 71):

        disconnected.observe(
            row, col, False, 0.8
        )

for row in range(85, 96):

    for col in range(85, 96):

        disconnected.observe(
            row, col, False, 0.8
        )

result = planner.plan(
    disconnected,
    drone,
    make_target(90, 90)
)

assert result["status"] == "NO_FEASIBLE_ROUTE"

passed("Disconnected free-region rejection")


# TEST 12: DETERMINISTIC ROUTES

repeat = planner.plan(
    local_map,
    drone,
    target
)

assert repeat == route

passed("Deterministic safe path generation")


# TEST 13: ACTUAL AUTONOMOUS ASSIGNMENTS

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

assert plan is not None

assignments = plan["allocation"]["assignments"]

assert len(assignments) == 5

drones = {
    d["drone_id"]: d
    for d in engine.exploration_controller.get_drones()
}

routes = []

print("\nAUTONOMOUS EXPLORATION ROUTES")

for assignment in assignments:

    drone_id = assignment["drone_id"]

    result = planner.plan(
        engine.maps[drone_id],
        drones[drone_id],
        assignment
    )

    routes.append(result)

    if result["status"] == "PATH_FOUND":

        validate_route(
            engine.maps[drone_id],
            result
        )

        print(
            f"D{drone_id:02d} | "
            f"PATH_FOUND | "
            f"Distance: {result['distance_m']:.2f}m | "
            f"Shift: {result['target_shift_m']:.2f}m | "
            f"Waypoints: {len(result['waypoints'])}"
        )

    else:

        assert result["path"] == []

        print(
            f"D{drone_id:02d} | "
            f"{result['status']}"
        )

successful = [
    route
    for route in routes
    if route["status"] == "PATH_FOUND"
]

assert len(successful) > 0

passed("Safe routes from autonomous local-map assignments")


# TEST 14: MOVEMENT PROTECTION

for state in engine.sim.states.values():

    assert abs(
        state.north - state.target_north
    ) < 1e-9

    assert abs(
        state.east - state.target_east
    ) < 1e-9

assert all(
    not route["execution_approved"]
    for route in successful
)

passed("No premature trajectory execution")


# TEST 15: SAFE MISSION COMPLETION

engine.land()

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

assert engine.minimum_observed_separation >= 5.0

passed("Safe mission completion")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "synthetic_route": route,
    "shifted_frontier_route": shifted,
    "autonomous_routes": routes,
    "successful_autonomous_routes": len(successful),
    "planner_metrics": planner.metrics(),
    "mission_status": engine.phase,
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "execution_time_s":
        time.monotonic() - started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/distributed_safe_path_planner_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL FIFTEEN DISTRIBUTED PATH TESTS PASSED")
print("=" * 60)

print("Autonomous assignments:", len(assignments))
print("Successful routes:", len(successful))
print("Rejected routes:", len(routes) - len(successful))
print("Planner metrics:", planner.metrics())
print("Mission status:", engine.phase)
print("Minimum separation:", engine.minimum_observed_separation)
print("Execution time:", report["execution_time_s"])
print("Report: data/distributed_safe_path_planner_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
