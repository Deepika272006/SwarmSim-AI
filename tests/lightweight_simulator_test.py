import math
import json
import time

from pathlib import Path

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
)


class TestConverter:

    def local_to_global(self, north, east):
        return north, east


sim = LightweightSimulator(
    converter=TestConverter(),
    reference_altitude=488.218
)

results = []
started = time.monotonic()


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def advance(seconds):

    for _ in range(round(seconds / 0.1)):

        sim.step(0.1)

        for state in sim.states.values():

            speed = math.hypot(
                state.velocity_north,
                state.velocity_east
            )

            assert speed <= 2.000001

            assert abs(
                state.velocity_down
            ) <= 1.000001

            assert state.altitude >= 0

        assert sim.minimum_separation() >= 5.0


print("=" * 60)
print("SWARMSIM AI - LIGHTWEIGHT SIMULATOR TEST")
print("=" * 60)


# TEST 1: INITIALIZATION

assert len(sim.agents) == 10

assert all(
    agent.connected
    for agent in sim.agents.values()
)

passed("Ten-drone initialization")


# TEST 2: SEPARATION

initial_separation = sim.minimum_separation()

assert initial_separation >= 9.0

print("Initial separation:", initial_separation)

passed("Initial separation")


# TEST 3: TAKEOFF

for drone_id in sim.agents:

    sim.arm(drone_id)
    sim.takeoff(drone_id, 10.0)

advance(11)

for drone_id, state in sim.states.items():

    assert abs(state.altitude - 10.0) < 0.001
    assert sim.agents[drone_id].armed
    assert sim.agents[drone_id].in_air

    print(
        f"D{drone_id:02d}",
        "Altitude:", round(state.altitude, 3),
        "Battery:", round(state.battery, 3)
    )

passed("Ten-drone simultaneous takeoff")


# TEST 4: NAVIGATION

for drone_id, state in sim.states.items():

    sim.goto(
        drone_id,
        state.north + 10,
        state.east + 5,
        10
    )

advance(7)

errors = []

for state in sim.states.values():

    error = math.hypot(
        state.north - state.target_north,
        state.east - state.target_east
    )

    errors.append(error)

    assert error < 0.001

passed("Ten-drone waypoint navigation")


# TEST 5: SPEED LIMITS

passed("Speed limits throughout movement")


# TEST 6: FAILURE INJECTION

sim.inject_failure(4)

assert not sim.agents[4].connected

assert sum(
    agent.connected
    for agent in sim.agents.values()
) == 9

failed_position = (
    sim.states[4].north,
    sim.states[4].east,
    sim.states[4].altitude
)

advance(5)

assert failed_position == (
    sim.states[4].north,
    sim.states[4].east,
    sim.states[4].altitude
)

try:

    sim.goto(4, 30, 30, 10)

except RuntimeError:

    pass

else:

    raise AssertionError(
        "Failed drone accepted navigation command"
    )

passed("Drone failure injection")


# TEST 7: RESTORATION

sim.restore(4)

assert all(
    agent.connected
    for agent in sim.agents.values()
)

passed("Drone restoration")


# TEST 8: LANDING

for drone_id in sim.agents:

    sim.land(drone_id)

advance(11)

for agent in sim.agents.values():

    assert not agent.armed
    assert not agent.in_air
    assert abs(agent.altitude) < 0.001

passed("Ten-drone landing and disarming")


elapsed = time.monotonic() - started

report = {
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "drone_count": 10,
    "tests_passed": len(results),
    "initial_separation_m": initial_separation,
    "final_separation_m": sim.minimum_separation(),
    "maximum_waypoint_error_m": max(errors),
    "simulation_time_s": sim.simulation_time,
    "wall_clock_time_s": elapsed,
    "simulation_speed_factor": (
        sim.simulation_time / elapsed
    ),
    "tests": results,
    "status": "ALL_TESTS_PASSED"
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/lightweight_simulator_report.json"
).write_text(
    json.dumps(report, indent=2)
)

print("\n" + "=" * 60)
print("ALL EIGHT SIMULATOR TESTS PASSED")
print("=" * 60)

print("Simulation time:", round(sim.simulation_time, 3))
print("Execution time:", round(elapsed, 4))
print("Maximum waypoint error:", max(errors))
print("Final separation:", sim.minimum_separation())

print(
    "Simulation speed factor:",
    round(sim.simulation_time / elapsed, 2)
)

print("Report: data/lightweight_simulator_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
