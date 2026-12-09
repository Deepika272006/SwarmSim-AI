import json
import math
import time

from pathlib import Path

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
)

from backend.app.communication.mesh_network import (
    MeshNetwork
)

from backend.app.communication.relay_planner import (
    RelayPlanner
)

from backend.app.communication.relay_trajectory import (
    RelayTrajectoryValidator
)

from backend.app.communication.scheduled_network import (
    ScheduledNetwork
)


class TestConverter:

    def local_to_global(self, north, east):
        return north, east


sim = LightweightSimulator(
    TestConverter(),
    488.218
)

mesh = MeshNetwork(15.0)

planner = RelayPlanner()

validator = RelayTrajectoryValidator(5.0)

started = time.monotonic()

history = []

print("=" * 60)
print("SWARMSIM AI - AUTONOMOUS RELAY RECOVERY")
print("=" * 60)


# Controlled ten-drone network.
# Two disconnected communication groups.

positions = {
    1: (0, 10),
    2: (0, 20),
    3: (25, 10),
    4: (25, 20),
    5: (0, 30),
    6: (-10, 10),
    7: (-10, 20),
    8: (35, 10),
    9: (35, 20),
    10: (35, 30)
}

for drone_id, position in positions.items():

    state = sim.states[drone_id]

    state.north, state.east = position

    state.target_north = state.north
    state.target_east = state.east

    sim.arm(drone_id)

    sim.takeoff(drone_id, 10.0)


# Simulated simultaneous takeoff.

for _ in range(110):

    sim.step(0.1)

    assert sim.minimum_separation() >= 5.0


baseline = mesh.update(sim.states)

assert baseline["online_drones"] == 10
assert baseline["partition_count"] == 2

print("INITIAL PARTITIONS:", baseline["partitions"])

print(
    "INITIAL REACHABILITY:",
    baseline["pair_reachability_percent"]
)

print("PASSED: Network partition detected")


# Verify communication cannot cross the partition.

network = ScheduledNetwork(
    mesh,
    seed=42,
    loss_factor=0.0
)

network.advance(sim.simulation_time)

network.submit(
    1, 3, "CONNECTIVITY_TEST", {}
)

network.dispatch()

assert network.metrics()["dropped"] == 1

print("PASSED: Initial communication unavailable")


# Select a relay.

plan = planner.plan(
    sim.states,
    workloads={5: 0},
    eligible_ids={5}
)

assert plan["status"] == "RELAY_PLAN_FOUND"

candidates = [
    plan["selected_relay"],
    *plan["alternatives"]
]

selected = None
validation = None

for candidate in candidates:

    result = validator.validate(
        candidate["drone_id"],
        candidate["target"],
        sim.states
    )

    if (
        result["approved"]
        and candidate["predicted_network"]["connected"]
    ):

        selected = candidate
        validation = result
        break

assert selected is not None, (
    "No safe reconnecting relay trajectory"
)

relay_id = selected["drone_id"]

target = selected["target"]

print("SELECTED RELAY:", relay_id)
print("TARGET:", target)

print(
    "PREDICTED MINIMUM SEPARATION:",
    validation["minimum_separation_m"]
)

print("PASSED: Safe relay trajectory selected")


# Record stationary peer positions.

peer_positions = {
    drone_id: (
        state.north,
        state.east,
        state.altitude
    )
    for drone_id, state in sim.states.items()
    if drone_id != relay_id
}


# Execute relay movement.

movement_started = sim.simulation_time

sim.goto(
    relay_id,
    target["north"],
    target["east"],
    target["altitude"]
)

minimum_separation = sim.minimum_separation()

reconnection_time = None

travelled = 0.0

relay = sim.states[relay_id]

previous = (
    relay.north,
    relay.east,
    relay.altitude
)

arrived = False

for step in range(600):

    sim.step(0.1)

    metrics = mesh.update(sim.states)

    network.advance(sim.simulation_time)

    separation = sim.minimum_separation()

    minimum_separation = min(
        minimum_separation,
        separation
    )

    assert separation >= 5.0 - 1e-8

    current = (
        relay.north,
        relay.east,
        relay.altitude
    )

    travelled += math.dist(
        previous, current
    )

    previous = current

    for drone_id, position in peer_positions.items():

        state = sim.states[drone_id]

        assert math.dist(
            position,
            (
                state.north,
                state.east,
                state.altitude
            )
        ) < 1e-6

    error = math.dist(
        current,
        (
            target["north"],
            target["east"],
            target["altitude"]
        )
    )

    elapsed = (
        sim.simulation_time - movement_started
    )

    history.append({
        "time_s": elapsed,
        "relay_position": current,
        "minimum_separation_m": separation,
        "partition_count": metrics["partition_count"],
        "reachability_percent":
            metrics["pair_reachability_percent"]
    })

    if (
        metrics["connected"]
        and reconnection_time is None
    ):

        reconnection_time = elapsed

        print(
            "NETWORK RECONNECTED AT:",
            round(elapsed, 3),
            "seconds"
        )

    if step % 10 == 0:

        print(
            f"TIME {elapsed:.1f}s | "
            f"ERROR {error:.2f}m | "
            f"PARTITIONS {metrics['partition_count']} | "
            f"SEPARATION {separation:.2f}m"
        )

    if error < 0.001:

        arrived = True
        break

assert arrived, "Relay movement timed out"

assert travelled > 0.5

assert reconnection_time is not None

print("PASSED: Autonomous relay movement")
print("PASSED: Continuous separation monitoring")
print("PASSED: Stationary peer protection")


# Verify restored network.

final = mesh.update(sim.states)

assert final["connected"]

assert final["reachable_pairs"] == 45

assert final["pair_reachability_percent"] == 100.0

print("PASSED: Ten-drone network reconnection")


# Verify actual simulated packet delivery.

network.submit(
    1,
    3,
    "RECOVERY_CONFIRMATION",
    {
        "relay_id": relay_id,
        "network_restored": True
    },
    priority=3
)

network.dispatch()

assert network.receive(3) == []

sim.step(1.0)

mesh.update(sim.states)

network.advance(sim.simulation_time)

messages = network.receive(3)

assert len(messages) == 1

assert relay_id in messages[0]["path"]

assert messages[0]["payload"][
    "network_restored"
]

print(
    "RESTORED PACKET ROUTE:",
    messages[0]["path"]
)

print("PASSED: Cross-partition packet delivery")


report = {
    "status": "AUTONOMOUS_RELAY_RECOVERY_PASSED",
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "drone_count": 10,
    "relay_id": relay_id,
    "target": target,
    "initial_network": baseline,
    "final_network": final,
    "reconnection_time_s": reconnection_time,
    "movement_duration_s": elapsed,
    "travel_distance_m": travelled,
    "minimum_separation_m": minimum_separation,
    "final_waypoint_error_m": error,
    "restored_packet_route": messages[0]["path"],
    "communication_metrics": network.metrics(),
    "execution_time_s": time.monotonic() - started,
    "history": history
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/autonomous_relay_report.json"
).write_text(
    json.dumps(report, indent=2, allow_nan=False)
)

print("\n" + "=" * 60)
print("AUTONOMOUS RELAY RECOVERY PASSED")
print("=" * 60)

print("Relay drone:", relay_id)
print("Initial partitions:", baseline["partition_count"])
print("Final partitions:", final["partition_count"])

print(
    "Initial reachability:",
    baseline["pair_reachability_percent"]
)

print(
    "Final reachability:",
    final["pair_reachability_percent"]
)

print("Recovery time:", reconnection_time)
print("Travel distance:", travelled)
print("Minimum separation:", minimum_separation)
print("Final waypoint error:", error)

print("Report: data/autonomous_relay_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
