import json
import math
import time
import numpy as np

from pathlib import Path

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


def passed(name):

    results.append(name)

    print("PASSED:", name)


def create_engine():

    return UnifiedMissionEngine(
        CoordinateConverter(
            47.3979709,
            8.5461636
        ),
        reference_altitude=488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )


def prepare(engine):

    engine.preflight()
    engine.takeoff()
    engine.step(0.1)
    engine.transition("EXPLORATION")
    engine.step(0.1)


print("="*60)
print("SWARMSIM AI - AUTONOMOUS TRAJECTORY EXECUTION")
print("="*60)


engine = create_engine()

executor = AutonomousTrajectoryExecutor(engine)


# TEST 1

result = executor.execute()

assert result["status"] == "EXECUTION_REJECTED"

assert result["reason"] == "INVALID_MISSION_PHASE"

passed("Grounded execution protection")


# TEST 2

distance = executor.segment_distance(
    np.array([-10.0, 0.0]),
    np.array([10.0, 0.0]),
    np.array([0.0, -10.0]),
    np.array([0.0, 10.0])
)

assert distance < 1e-9

passed("Continuous between-step collision detection")


prepare(engine)


# TEST 3

assert engine.get_exploration_plan() is not None

assert len(
    engine.get_exploration_plan()
    ["allocation"]["assignments"]
) == 5

passed("Autonomous exploration plan availability")


# TEST 4

print("\nEXECUTING AUTONOMOUS EXPLORATION...")

result = executor.execute()

print("Execution status:", result["status"])
print("Reason:", result.get("reason"))
print("Completed drones:", result.get("completed_drones"))
print("Distance:", result.get("total_distance_m"))
print("New scans:", result.get("new_scans"))

assert result["status"] == "EXECUTION_COMPLETED", result.get("reason")

assert result["completed_drones"] == (
    result["scheduled_drones"]
)

passed("Autonomous coordinated waypoint execution")


# TEST 5

assert len(result["completed_drones"]) > 0

assert result["total_distance_m"] > 0

passed("Actual autonomous horizontal movement")


# TEST 6

assert result["maximum_tracking_error_m"] <= 0.001

passed("Precise trajectory tracking")


# TEST 7

assert math.isclose(
    result["actual_duration_s"],
    result["predicted_duration_s"],
    abs_tol=1e-6
)

passed("Event-aligned execution timing")


# TEST 8

assert result["measured_minimum_separation_m"] >= 5.0

assert math.isclose(
    result["measured_minimum_separation_m"],
    result["predicted_minimum_separation_m"],
    abs_tol=1e-5
)

passed("Measured continuous swarm separation")


# TEST 9

for d in result["schedule"]["stationary_drones"]:

    assert math.dist(
        result["initial_positions"][d],
        result["final_positions"][d]
    ) <= 1e-9

passed("Protected stationary drone positions")


# TEST 10

for d in result["completed_drones"]:

    goal = result["schedule"]["trajectories"][d]["points"][-1]

    assert math.dist(
        result["final_positions"][d],
        goal
    ) <= 0.001

passed("Autonomous observation destination arrival")


# TEST 11

assert result["new_scans"] > 0

passed("Continuous LiDAR mapping during movement")


# TEST 12

assert math.isclose(
    engine.sim.simulation_time,
    engine.network.clock,
    abs_tol=1e-9
)

passed("Synchronized communication and simulation clocks")


# TEST 13

events = [
    item
    for item in engine.events
    if item["event"] == "EXPLORATION_TASK_COMPLETED"
]

assert len(events) == len(result["completed_drones"])

passed("Automatic exploration task completion events")


# TEST 14

for state in engine.sim.states.values():

    assert math.hypot(
        state.north-state.target_north,
        state.east-state.target_east
    ) <= 1e-9

passed("Stationary hold after schedule completion")


# TEST 15

engine.land()

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

passed("Safe landing after autonomous exploration")


# FAILURE INJECTION SCENARIO

print("\nTESTING FAILURE INTERRUPTION...")

failure_engine = create_engine()

prepare(failure_engine)

failure_executor = AutonomousTrajectoryExecutor(
    failure_engine
)

original_step = failure_engine.step

failure_started = failure_engine.sim.simulation_time

injected = False


def step_with_failure(dt=0.1):

    global injected

    original_step(dt)

    elapsed = (
        failure_engine.sim.simulation_time
        - failure_started
    )

    if elapsed >= 1.0 and not injected:

        failure_engine.sim.inject_failure(4)

        injected = True

        print("INJECTED FAILURE: D04")


failure_engine.step = step_with_failure

try:

    interrupted = failure_executor.execute()

finally:

    failure_engine.step = original_step


# TEST 16

assert injected

assert interrupted["status"] == (
    "EXECUTION_INTERRUPTED"
)

assert interrupted["reason"] == (
    "SWARM_HEALTH_CHANGED"
)

passed("Failure-triggered execution interruption")


# TEST 17

for state in failure_engine.sim.states.values():

    if not state.failed:

        assert math.hypot(
            state.north-state.target_north,
            state.east-state.target_east
        ) <= 1e-9

assert failure_executor.running is False

passed("Immediate healthy-drone movement cancellation")


# TEST 18

positions = {
    d: (state.north, state.east)
    for d, state in failure_engine.sim.states.items()
}

failure_engine.step(0.1)

for d, state in failure_engine.sim.states.items():

    assert math.dist(
        positions[d],
        (state.north, state.east)
    ) <= 1e-9

passed("No residual movement after interruption")


# TEST 19

failure_engine.sim.restore(4)

failure_engine.step(0.1)

failure_engine.land()

assert failure_engine.phase == "COMPLETED"

assert all(
    not state.armed
    for state in failure_engine.sim.states.values()
)

passed("Controlled restoration and landing")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "tests": results,
    "normal_execution": result,
    "failure_execution": interrupted,
    "executor_metrics": executor.metrics(),
    "failure_executor_metrics":
        failure_executor.metrics(),
    "mission_status": engine.phase,
    "failure_mission_status": failure_engine.phase,
    "execution_time_s": time.monotonic()-started
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/autonomous_trajectory_executor_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\nAUTONOMOUS MOVEMENT RESULTS")

for d in result["completed_drones"]:

    print(
        f"D{d:02d} | COMPLETED | "
        f"Distance: "
        f"{result['distance_per_drone_m'][d]:.3f}m"
    )

print("\n"+"="*60)
print("ALL NINETEEN EXECUTION TESTS PASSED")
print("="*60)

print("Completed drones:", result["completed_drones"])
print("Deferred routes:", result["deferred_routes"])
print("Total distance:", result["total_distance_m"])
print("Predicted duration:", result["predicted_duration_s"])
print("Actual duration:", result["actual_duration_s"])
print("Predicted separation:", result["predicted_minimum_separation_m"])
print("Measured separation:", result["measured_minimum_separation_m"])
print("Maximum tracking error:", result["maximum_tracking_error_m"])
print("Simulation steps:", result["simulation_steps"])
print("New LiDAR scans:", result["new_scans"])
print("Failure response:", interrupted["status"])
print("Failure reason:", interrupted["reason"])
print("Mission status:", engine.phase)
print("Failure mission status:", failure_engine.phase)
print("Execution time:", report["execution_time_s"])
print("Report: data/autonomous_trajectory_executor_report.json")
print("AUTONOMOUS LIGHTWEIGHT SIMULATOR MOVEMENT EXECUTED")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
