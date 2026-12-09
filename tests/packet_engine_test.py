import json

from pathlib import Path

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
)

from backend.app.communication.mesh_network import (
    MeshNetwork
)

from backend.app.communication.packet_engine import (
    PacketEngine
)


class TestConverter:

    def local_to_global(self, north, east):
        return north, east


sim = LightweightSimulator(
    TestConverter(),
    488.218
)

mesh = MeshNetwork(15.0)

mesh.update(sim.states)

engine = PacketEngine(
    mesh,
    seed=42,
    loss_factor=0.0
)

results = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


print("=" * 60)
print("SWARMSIM AI - PACKET COMMUNICATION TEST")
print("=" * 60)


# TEST 1: DIRECT DELIVERY

result = engine.send(
    1,
    2,
    "HEARTBEAT",
    {"status": "ONLINE"}
)

assert result["status"] == "DELIVERED"
assert result["hops"] == 1

print("Direct delivery:", result)

passed("Direct packet delivery")


# TEST 2: MULTI-HOP DELIVERY

result = engine.send(
    1,
    3,
    "MAP_UPDATE",
    {"cells": [10, 20, 30]}
)

assert result["status"] == "DELIVERED"
assert result["hops"] > 1

print("Multi-hop delivery:", result)

passed("Multi-hop packet forwarding")


# TEST 3: PAYLOAD INTEGRITY

payload = {
    "region": 4,
    "waypoints": [1, 2, 3],
    "priority": "HIGH"
}

packet = engine.create_packet(
    1,
    5,
    "TASK_ASSIGNMENT",
    payload
)

payload["waypoints"].append(99)

result = engine.transmit(packet)

assert result["status"] == "DELIVERED"

received = engine.receive(5)

assert len(received) == 1

assert received[0]["payload"] == {
    "region": 4,
    "waypoints": [1, 2, 3],
    "priority": "HIGH"
}

passed("Payload integrity")


# TEST 4: DUPLICATE REJECTION

result = engine.transmit(packet)

assert result["status"] == "DUPLICATE_REJECTED"
assert engine.receive(5) == []

passed("Duplicate packet rejection")


# TEST 5: BROADCAST

broadcast = engine.broadcast(
    1,
    "MISSION_COMMAND",
    {"mission": "EXPLORE"}
)

assert len(broadcast) == 9

assert all(
    item["status"] == "DELIVERED"
    for item in broadcast
)

passed("Nine-recipient swarm broadcast")


# TEST 6: CONTROLLED RETRIES

retry_engine = PacketEngine(
    mesh,
    seed=42,
    loss_factor=1.0,
    max_retries=3
)

# Force first transmission to fail,
# followed by successful transmission.

draws = iter([0.0, 0.99])

retry_engine.random.random = (
    lambda: next(draws)
)

result = retry_engine.send(
    1,
    2,
    "FAILURE_ALERT",
    {"drone": 4}
)

assert result["status"] == "DELIVERED"
assert result["retries"] == 1

assert retry_engine.metrics()[
    "failed_transmissions"
] == 1

print("Retry result:", result)

# Force all transmission attempts to fail.

retry_engine.random.random = lambda: 0.0

result = retry_engine.send(
    1,
    2,
    "TEST_LOSS",
    {}
)

assert result["status"] == "LINK_FAILURE"
assert result["retries"] == 3

passed("Bounded retries and packet loss")


# TEST 7: DRONE FAILURE

sim.inject_failure(4)

mesh.update(sim.states)

result = engine.send(
    1,
    10,
    "FAILURE_ALERT",
    {"failed_drone": 4}
)

assert result["status"] == "DELIVERED"
assert 4 not in result["path"]

print("Post-failure route:", result["path"])

passed("Communication after drone failure")


# TEST 8: UNREACHABLE DESTINATION

result = engine.send(
    1,
    4,
    "HEARTBEAT",
    {}
)

assert result["status"] == "NO_ROUTE"

passed("Unreachable destination handling")


# TEST 9: RESTORATION

sim.restore(4)

mesh.update(sim.states)

result = engine.send(
    1,
    4,
    "ROLE_UPDATE",
    {"role": "MAPPER"}
)

assert result["status"] == "DELIVERED"

passed("Communication restoration")


# TEST 10: PACKET BENCHMARK

benchmark = PacketEngine(
    mesh,
    seed=42,
    loss_factor=0.5,
    max_retries=3
)

for cycle in range(100):

    for source in range(1, 11):

        destination = (
            (source + cycle) % 10
        ) + 1

        if destination == source:

            destination = (
                destination % 10
            ) + 1

        benchmark.send(
            source,
            destination,
            "POSITION_UPDATE",
            {
                "cycle": cycle,
                "drone_id": source
            },
            simulation_time=cycle * 0.1
        )

metrics = benchmark.metrics()

assert metrics["packets_created"] == 1000

assert (
    metrics["packets_delivered"] +
    metrics["packets_dropped"]
) == 1000

assert metrics["retries"] > 0

assert metrics[
    "delivery_ratio_percent"
] >= 95.0

assert metrics["average_latency_ms"] > 0

received_count = sum(
    len(benchmark.receive(drone_id))
    for drone_id in range(1, 11)
)

assert received_count == metrics[
    "packets_delivered"
]

passed("1000-packet communication benchmark")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "functional_metrics": engine.metrics(),
    "retry_metrics": retry_engine.metrics(),
    "benchmark_metrics": metrics,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/packet_engine_report.json"
).write_text(
    json.dumps(report, indent=2)
)

print("\n" + "=" * 60)
print("ALL TEN PACKET COMMUNICATION TESTS PASSED")
print("=" * 60)

for key, value in metrics.items():

    print(f"{key}: {value}")

print("Report: data/packet_engine_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
