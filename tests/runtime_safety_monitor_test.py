import json
import math
import time
import numpy as np

from pathlib import Path

from backend.app.exploration.runtime_safety_monitor import (
    RuntimeSafetyMonitor
)

from backend.app.exploration.autonomous_trajectory_executor import (
    AutonomousTrajectoryExecutor
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()

results = []
reports = {}


def passed(name):

    results.append(name)

    print("PASSED:", name)


engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True,
    autonomous_exploration=True
)

executor = AutonomousTrajectoryExecutor(engine)


def monitor():

    return RuntimeSafetyMonitor(
        engine,
        executor.check_segment
    )


def positions():

    return {
        d: np.array([
            state.north,
            state.east
        ], dtype=float)
        for d, state in engine.sim.states.items()
    }


def proposed():

    return {
        d: p.copy()
        for d, p in positions().items()
    }


def rejected(name, m, result, reason):

    assert result["approved"] is False

    assert result["reason"] == reason, result

    assert m.latched

    assert m.stats["emergency_holds"] == 1

    reports[name] = result

    passed(name)


print("="*60)
print("SWARMSIM AI - RUNTIME SAFETY MONITOR")
print("="*60)


# TEST 1

m = monitor()

result = m.evaluate(
    positions(), proposed(), [], 0.1
)

rejected(
    "Grounded mission protection",
    m, result,
    "INVALID_MISSION_PHASE"
)


engine.preflight()
engine.takeoff()
engine.step(0.1)
engine.transition("EXPLORATION")
engine.step(0.1)


# TEST 2

m = monitor()

result = m.evaluate(
    positions(), proposed(), [], 0.1
)

assert result["approved"]

assert result["pairs_checked"] == 45

passed("Complete 45-pair runtime monitoring")


# TEST 3

m = monitor()

after = proposed()

after[1][0] += 0.1

result = m.evaluate(
    positions(), after, [1], 0.1
)

assert result["approved"], result

assert m.stats["clearance_checks"] == 1

passed("Safe autonomous movement approval")


# TEST 4

m = monitor()

result = m.evaluate(
    positions(), proposed(), [], 0.2
)

rejected(
    "Invalid simulation interval protection",
    m, result,
    "INVALID_STEP_DURATION"
)


# TEST 5

m = monitor()

after = proposed()

del after[10]

result = m.evaluate(
    positions(), after, [], 0.1
)

rejected(
    "Incomplete swarm protection",
    m, result,
    "INCOMPLETE_SWARM_STATE"
)


# TEST 6

m = monitor()

after = proposed()

after[1][0] += 1.0

result = m.evaluate(
    positions(), after, [1], 0.1
)

rejected(
    "Horizontal speed limit protection",
    m, result,
    "SPEED_LIMIT"
)


# TEST 7

m = monitor()

after = proposed()

after[6][0] += 0.1

result = m.evaluate(
    positions(), after, [6], 0.1
)

rejected(
    "Protected role movement protection",
    m, result,
    "UNAUTHORIZED_MOVEMENT"
)


# TEST 8

m = monitor()

before = positions()

before[1][0] += 0.01

result = m.evaluate(
    before, proposed(), [], 0.1
)

rejected(
    "Unexpected position detection",
    m, result,
    "UNEXPECTED_POSITION"
)


# TEST 9

m = monitor()

state = engine.sim.states[1]

state.target_north += 1.0

result = m.evaluate(
    positions(), proposed(), [], 0.1
)

rejected(
    "Unexpected navigation command detection",
    m, result,
    "UNEXPECTED_ACTIVE_COMMAND"
)

assert state.target_north == state.north


# TEST 10

m = monitor()

state.target_altitude += 1.0

result = m.evaluate(
    positions(), proposed(), [], 0.1
)

rejected(
    "Unexpected vertical movement protection",
    m, result,
    "UNEXPECTED_VERTICAL_COMMAND"
)


# TEST 11

m = monitor()

battery = state.battery

state.battery = 20.0

try:

    result = m.evaluate(
        positions(), proposed(), [], 0.1
    )

    rejected(
        "Low battery protection",
        m, result,
        "BATTERY_LIMIT"
    )

finally:

    state.battery = battery


# TEST 12

m = monitor()

agent = engine.sim.agents[1]

agent.connected = False

try:

    result = m.evaluate(
        positions(), proposed(), [], 0.1
    )

    rejected(
        "Disconnected telemetry protection",
        m, result,
        "DRONE_UNAVAILABLE"
    )

finally:

    agent.connected = True


# TEST 13

m = monitor()

after = proposed()

after[1][0] = float("nan")

result = m.evaluate(
    positions(), after, [1], 0.1
)

rejected(
    "Non-finite trajectory protection",
    m, result,
    "INVALID_TRAJECTORY_POINT"
)


# TEST 14: LATCH MUST PREVENT RESTART

result = m.evaluate(
    positions(), proposed(), [], 0.1
)

assert result["status"] == "SAFETY_LATCHED"

assert not result["approved"]

assert m.stats["emergency_holds"] == 1

passed("Persistent emergency safety latch")


# TEST 15: NEW OBSTACLE EVIDENCE

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)

local_map = engine.maps[1]

grid = DistributedMapAdapter(local_map)

cell = grid.world_to_grid(
    state.north,
    state.east
)

for _ in range(20):

    local_map.observe(
        cell[0],
        cell[1],
        True,
        0.99
    )

m = monitor()

after = proposed()

after[1][0] += 0.1

result = m.evaluate(
    positions(), after, [1], 0.1
)

rejected(
    "New obstacle evidence invalidation",
    m, result,
    "OBSTACLE_CLEARANCE_FAILED"
)


# TEST 16: INDEPENDENT COLLISION SCENARIO
# Use a separate synthetic engine so that the
# normal mission positions remain unchanged.

collision_engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True,
    autonomous_exploration=True
)

collision_engine.preflight()
collision_engine.takeoff()
collision_engine.transition("EXPLORATION")

for d, s in collision_engine.sim.states.items():

    s.north = 0.0
    s.east = 10.0+10.0*d
    s.target_north = s.north
    s.target_east = s.east

a = collision_engine.sim.states[1]
b = collision_engine.sim.states[2]

a.east = 20.0
b.east = 25.1

a.target_east = a.east
b.target_east = b.east

collision_engine.sim.publish_telemetry()

before = {
    d: np.array([s.north, s.east])
    for d, s in collision_engine.sim.states.items()
}

after = {
    d: p.copy()
    for d, p in before.items()
}

after[1][1] += 0.2
after[2][1] -= 0.2

# Isolate collision geometry from map validation.
# The real clearance checker was tested above.

m = RuntimeSafetyMonitor(
    collision_engine,
    lambda drone_id, start, end: None
)

result = m.evaluate(
    before, after, [1, 2], 0.1
)

rejected(
    "Predicted collision emergency hold",
    m, result,
    "PREDICTED_COLLISION"
)

assert result["predicted_separation_m"] < 5.0


# TEST 17

m = monitor()

engine.sim.inject_failure(4)

result = m.evaluate(
    positions(), proposed(), [], 0.1
)

rejected(
    "Drone failure emergency hold",
    m, result,
    "DRONE_UNAVAILABLE"
)

engine.sim.restore(4)
engine.step(0.1)


# TEST 18

assert any(
    event["event"] == "RUNTIME_SAFETY_STOP"
    for event in engine.events
)

assert all(
    math.hypot(
        s.north-s.target_north,
        s.east-s.target_east
    ) <= 1e-9
    for s in engine.sim.states.values()
)

passed("Structured safety events and movement cancellation")


# TEST 19

engine.land()
collision_engine.land()

assert engine.phase == "COMPLETED"

assert collision_engine.phase == "COMPLETED"

assert all(
    not s.armed and s.altitude <= 0.001
    for e in (engine, collision_engine)
    for s in e.sim.states.values()
)

passed("Controlled mission completion after safety tests")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "fault_injection_results": reports,
    "safety_events": [
        event for event in engine.events
        if event["event"] == "RUNTIME_SAFETY_STOP"
    ],
    "mission_status": engine.phase,
    "execution_time_s": time.monotonic()-started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/runtime_safety_monitor_report.json"
).write_text(
    json.dumps(report, indent=2, allow_nan=False)
)

print("\n"+"="*60)
print("ALL NINETEEN RUNTIME SAFETY TESTS PASSED")
print("="*60)

print("Tests passed:", len(results))
print("Fault scenarios:", len(reports))
print("Mission status:", engine.phase)
print("Execution time:", report["execution_time_s"])
print("Report: data/runtime_safety_monitor_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
