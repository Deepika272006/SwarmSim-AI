import json
import math
import time
import numpy as np

from copy import deepcopy
from pathlib import Path
from itertools import combinations

from backend.app.exploration.multi_drone_trajectory_coordinator import (
    MultiDroneTrajectoryCoordinator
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

coordinator = MultiDroneTrajectoryCoordinator()

planner = DistributedSafePathPlanner()

scheduler = coordinator.scheduler


def passed(name):

    results.append(name)

    print("PASSED:", name)


def trajectory(points):

    points = np.asarray(
        points, dtype=float
    )

    distances = np.linalg.norm(
        np.diff(points, axis=0),
        axis=1
    )

    times = np.concatenate((
        [0.0],
        np.cumsum(distances/2.0)
    ))

    return {
        "points": points,
        "times": times,
        "duration": float(times[-1])
    }


print("=" * 60)
print("SWARMSIM AI - MULTI-DRONE TRAJECTORY COORDINATION")
print("=" * 60)


# TEST 1: ACTUAL START POSITION

sample = coordinator.build_trajectory(
    {"north": 10.2, "east": 10.3},
    {
        "waypoints": [
            {"north": 10.5, "east": 10.5},
            {"north": 11.5, "east": 10.5}
        ]
    }
)

assert np.allclose(
    sample["points"][0],
    [10.2, 10.3]
)

assert math.isclose(
    sample["duration"],
    (math.hypot(0.3, 0.2)+1.0)/2.0
)

passed("Actual-position trajectory construction")


# TEST 2: CONTINUOUS CROSSING CONFLICT

crossing = {
    1: trajectory([
        (-10.0, 0.0),
        (10.0, 0.0)
    ]),
    2: trajectory([
        (0.0, -10.0),
        (0.0, 10.0)
    ])
}

initial = scheduler.evaluate(
    crossing,
    {1: 0.0, 2: 0.0}
)

assert len(initial["conflicts"]) == 1

assert initial["minimum_separation_m"] < 1e-9

passed("Continuous crossing collision detection")


# TEST 3: DEPARTURE DELAY RESOLUTION

resolved = scheduler.schedule(crossing)

assert resolved["status"] == "SCHEDULE_APPROVED"

assert resolved["remaining_conflicts"] == 0

assert resolved["minimum_separation_m"] >= (
    5.0-1e-9
)

assert any(
    delay > 0
    for delay in resolved["delays"].values()
)

passed("Adaptive departure-delay conflict resolution")


# TEST 4: STATIONARY DRONE PROTECTION

blocked = {
    1: trajectory([
        (-10.0, 0.0),
        (10.0, 0.0)
    ]),
    2: trajectory([
        (0.0, 0.0)
    ])
}

result = scheduler.schedule(blocked)

assert result["status"] == (
    "UNRESOLVED_CONFLICTS"
)

assert result["remaining_conflicts"] == 1

passed("Stationary obstacle drone protection")


# TEST 5: DESTINATION OCCUPANCY AFTER ARRIVAL

arrival = {
    1: trajectory([
        (-10.0, 0.0),
        (0.0, 0.0)
    ]),
    2: trajectory([
        (0.0, -20.0),
        (0.0, 0.0)
    ])
}

result = scheduler.schedule(arrival)

assert result["status"] == (
    "UNRESOLVED_CONFLICTS"
)

passed("Persistent destination occupancy protection")


# INITIALIZE REAL AUTONOMOUS PLANNING PIPELINE

engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True,
    autonomous_exploration=True
)


# TEST 6: MISSION PHASE PROTECTION

result = coordinator.coordinate(
    engine, []
)

assert result["reason"] == (
    "INVALID_MISSION_PHASE"
)

passed("Grounded coordination protection")


engine.preflight()
engine.takeoff()
engine.step(0.1)

engine.transition("EXPLORATION")
engine.step(0.1)

plan = engine.get_exploration_plan()

drones = {
    d["drone_id"]: d
    for d in
    engine.exploration_controller.get_drones()
}

routes = []

for assignment in plan["allocation"]["assignments"]:

    drone_id = assignment["drone_id"]

    route = planner.plan(
        engine.maps[drone_id],
        drones[drone_id],
        assignment
    )

    assert route["status"] == "PATH_FOUND"

    routes.append(route)

assert len(routes) == 5


# TEST 7: DUPLICATE ROUTE PROTECTION

result = coordinator.coordinate(
    engine,
    [routes[0], routes[0]]
)

assert result["reason"] == (
    "DUPLICATE_DRONE_ROUTE"
)

passed("Duplicate drone trajectory protection")


# TEST 8: EXISTING MOVEMENT PROTECTION

state = engine.sim.states[1]

original = state.target_north

state.target_north += 1.0

try:

    result = coordinator.coordinate(
        engine, routes
    )

    assert result["reason"] == (
        "SWARM_NOT_STATIONARY"
    )

finally:

    state.target_north = original

passed("Existing movement coordination protection")


# TEST 9: EMPTY ROUTE HANDLING

result = coordinator.coordinate(
    engine, []
)

assert result["reason"] == (
    "NO_FEASIBLE_MOVING_ROUTES"
)

assert result["stationary_drones"] == (
    list(range(1, 11))
)

passed("Safe empty schedule handling")


# TEST 10: PROTECTED MISSION ROLE

protected = deepcopy(routes[0])

protected["drone_id"] = 6

result = coordinator.coordinate(
    engine, [protected]
)

assert result["deferred_routes"][6] == (
    "PROTECTED_MISSION_ROLE"
)

passed("Protected non-exploration role handling")


# TEST 11: INVALID ROUTE REVALIDATION

invalid = deepcopy(routes[0])

invalid["waypoints"][0]["altitude"] += 2.0

result = coordinator.coordinate(
    engine, [invalid]
)

assert result["deferred_routes"][
    invalid["drone_id"]
] == "ALTITUDE_MISMATCH"

passed("Fresh continuous route revalidation")


# TEST 12: AUTONOMOUS SWARM COORDINATION

print("\nCOORDINATING FIVE AUTONOMOUS ROUTES...")

schedule = coordinator.coordinate(
    engine, routes
)

print("Schedule status:", schedule["status"])

print(
    "Deferred routes:",
    schedule.get("deferred_routes")
)

assert schedule["status"] == (
    "SCHEDULE_APPROVED"
)

assert len(
    schedule["scheduled_drones"]
) > 0

assert schedule["remaining_conflicts"] == 0

passed("Autonomous exploration trajectory coordination")


# TEST 13: ALL 45 DRONE PAIRS

assert schedule["pairs_checked"] == 45

assert len(schedule["trajectories"]) == 10

assert all(
    not pair["conflict"]
    for pair in schedule["pair_results"]
)

assert schedule["minimum_separation_m"] >= (
    5.0-1e-9
)

passed("Continuous separation across all 45 drone pairs")


# TEST 14: STATIONARY DRONES REMAIN RESERVED

for drone_id in schedule["stationary_drones"]:

    item = schedule["trajectories"][drone_id]

    assert item["moving"] is False

    assert item["duration"] == 0.0

    assert item["points"] == [[
        drones[drone_id]["north"],
        drones[drone_id]["east"]
    ]]

assert set(range(6, 11)).issubset(
    schedule["stationary_drones"]
)

passed("Stationary and protected drone reservations")


# TEST 15: FINAL DESTINATION SPACING

for first, second in combinations(
    schedule["scheduled_drones"], 2
):

    a = schedule["trajectories"][first]

    b = schedule["trajectories"][second]

    assert math.dist(
        a["points"][-1],
        b["points"][-1]
    ) >= 8.0-1e-9

passed("Shifted destination spacing validation")


# TEST 16: INDEPENDENT SCHEDULE VERIFICATION

trajectories = {}

for drone_id, item in (
    schedule["trajectories"].items()
):

    points = np.asarray(item["points"])

    times = np.asarray(item["times"])

    trajectories[drone_id] = {
        "points": points,
        "times": times,
        "duration": item["duration"]
    }

    for a, b, t0, t1 in zip(
        points,
        points[1:],
        times,
        times[1:]
    ):

        assert t1 > t0

        speed = np.linalg.norm(b-a)/(t1-t0)

        assert speed <= 2.0+1e-9

pairs = scheduler.detector.detect(
    trajectories
)

assert len(pairs) == 45

assert not any(
    pair["conflict"]
    for pair in pairs
)

passed("Serialized trajectory timing and safety verification")


# TEST 17: NO PREMATURE EXECUTION

assert schedule["execution_approved"] is False

for state in engine.sim.states.values():

    assert math.hypot(
        state.north-state.target_north,
        state.east-state.target_east
    ) < 1e-9

passed("No premature autonomous movement")


# TEST 18: SAFE MISSION COMPLETION

engine.land()

assert engine.phase == "COMPLETED"

assert engine.minimum_observed_separation >= 5.0

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

passed("Safe ten-drone mission completion")


print("\nCOORDINATED SWARM SCHEDULE")

for drone_id, item in sorted(
    schedule["trajectories"].items()
):

    status = (
        "SCHEDULED"
        if item["moving"]
        else "STATIONARY"
    )

    print(
        f"D{drone_id:02d} | "
        f"{status} | "
        f"Delay: {schedule['delays'][drone_id]:.2f}s | "
        f"Duration: {item['duration']:.2f}s"
    )


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "synthetic_crossing_resolution": resolved,
    "autonomous_schedule": schedule,
    "coordinator_metrics": coordinator.metrics(),
    "mission_status": engine.phase,
    "minimum_observed_separation_m":
        engine.minimum_observed_separation,
    "execution_time_s":
        time.monotonic()-started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/multi_drone_trajectory_coordinator_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL EIGHTEEN COORDINATION TESTS PASSED")
print("=" * 60)

print("Autonomous routes:", len(routes))
print("Scheduled drones:", schedule["scheduled_drones"])
print("Stationary drones:", schedule["stationary_drones"])
print("Deferred routes:", schedule["deferred_routes"])
print("Initial conflicts:", schedule["initial_conflicts"])
print("Remaining conflicts:", schedule["remaining_conflicts"])
print("Drone pairs checked:", schedule["pairs_checked"])
print("Predicted separation:", schedule["minimum_separation_m"])
print("Scheduled duration:", schedule["mission_duration_s"])
print("Coordinator metrics:", coordinator.metrics())
print("Mission status:", engine.phase)
print("Execution time:", report["execution_time_s"])
print("Report: data/multi_drone_trajectory_coordinator_report.json")
print("NO EXPLORATION MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
