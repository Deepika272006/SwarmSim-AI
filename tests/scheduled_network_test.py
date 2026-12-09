import json
import math

from pathlib import Path
from types import SimpleNamespace

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
)

from backend.app.communication.mesh_network import (
    MeshNetwork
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

mesh.update(sim.states)

results = []


def new_network():

    return ScheduledNetwork(
        mesh,
        seed=42,
        loss_factor=0.0
    )


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def node(north, east):

    return SimpleNamespace(
        north=north,
        east=east,
        altitude=10.0,
        battery=100.0,
        failed=False
    )


print("=" * 60)
print("SWARMSIM AI - SCHEDULED NETWORK TEST")
print("=" * 60)


# TEST 1: DELAYED DELIVERY

network = new_network()

packet_id = network.submit(
    1, 2, "HEARTBEAT", {}
)

network.dispatch()

assert network.receive(2) == []

network.advance(0.01)

assert network.receive(2) == []

network.advance(0.03)

messages = network.receive(2)

assert len(messages) == 1
assert messages[0]["packet_id"] == packet_id

print(
    "Simulated delivery time:",
    messages[0]["delivered_at"]
)

passed("Time-scheduled packet delivery")


# TEST 2: EMERGENCY PRIORITY

network = new_network()

background = network.submit(
    1, 2, "MAP_UPDATE", {}, priority=0
)

normal = network.submit(
    1, 2, "POSITION_UPDATE", {}, priority=1
)

emergency = network.submit(
    1, 2, "FAILURE_ALERT", {}, priority=3
)

critical = network.submit(
    1, 2, "TASK_ASSIGNMENT", {}, priority=2
)

order = network.dispatch(limit=4)

assert order == [
    emergency,
    critical,
    normal,
    background
]

print("Priority dispatch order:", order)

passed("Emergency message prioritization")


# TEST 3: FIFO ORDER

network = new_network()

first = network.submit(
    1, 2, "POSITION_UPDATE", {}, priority=1
)

second = network.submit(
    1, 2, "POSITION_UPDATE", {}, priority=1
)

assert network.dispatch() == [
    first,
    second
]

passed("Equal-priority FIFO ordering")


# TEST 4: QUEUE MANAGEMENT

network = new_network()

for _ in range(5):

    network.submit(
        1, 2, "MAP_UPDATE", {}
    )

assert len(network.dispatch(limit=2)) == 2

assert network.metrics()["queued"] == 3
assert network.metrics()["in_flight"] == 2

network.advance(1.0)

assert len(network.receive(2)) == 2

assert len(network.dispatch(limit=3)) == 3

network.advance(2.0)

assert len(network.receive(2)) == 3

assert network.metrics()["queued"] == 0
assert network.metrics()["in_flight"] == 0

passed("Dispatch limits and queue management")


# TEST 5: DESTINATION FAILURE

network = new_network()

network.submit(
    1, 4, "TASK_ASSIGNMENT", {}
)

network.dispatch()

sim.inject_failure(4)

mesh.update(sim.states)

network.advance(1.0)

assert network.receive(4) == []

assert network.metrics()[
    "destination_lost"
] == 1

sim.restore(4)

mesh.update(sim.states)

passed("Destination failure during transmission")


# TEST 6: RELAY FAILURE

controlled = {
    1: node(0, 10),
    2: node(10, 15),
    3: node(10, 0),
    4: node(20, 10)
}

mesh.update(controlled)

network = new_network()

network.submit(
    1, 4, "MAP_UPDATE", {}
)

network.dispatch()

original_path = mesh.route(1, 4)["path"]

assert original_path == [1, 2, 4]

controlled[2].failed = True

mesh.update(controlled)

network.advance(1.0)

assert network.receive(4) == []

assert network.metrics()[
    "route_invalidated"
] == 1

passed("Relay failure during transmission")


# TEST 7: NETWORK RECOVERY

network.submit(
    1,
    4,
    "FAILURE_ALERT",
    {"failed_relay": 2},
    priority=3
)

network.dispatch()

network.advance(2.0)

messages = network.receive(4)

assert len(messages) == 1

assert messages[0]["path"] == [
    1, 3, 4
]

print("Original path:", original_path)
print("Recovered path:", messages[0]["path"])

passed("Alternative route after relay failure")


# TEST 8: CLOCK VALIDATION

try:

    network.advance(1.0)

except ValueError:

    pass

else:

    raise AssertionError(
        "Backward clock accepted"
    )

passed("Monotonic simulation clock")


# TEST 9: LATENCY ACCOUNTING

mesh.update(sim.states)

network = new_network()

network.submit(
    1, 2, "MAP_UPDATE", {}
)

network.advance(2.0)

network.dispatch()

network.advance(3.0)

message = network.receive(2)[0]

assert math.isclose(
    message["delivery_latency_s"],
    2.0272,
    abs_tol=0.000001
)

print(
    "Queue-inclusive latency:",
    message["delivery_latency_s"]
)

passed("Queue-inclusive latency accounting")


# TEST 10: PACKET ACCOUNTING

network = new_network()

for source in range(1, 11):

    for destination in range(1, 11):

        if source == destination:
            continue

        network.submit(
            source,
            destination,
            "POSITION_UPDATE",
            {"drone_id": source},
            priority=1
        )

assert network.metrics()["submitted"] == 90

for cycle in range(9):

    network.dispatch(limit=10)

    network.advance(
        (cycle + 1) * 0.5
    )

metrics = network.metrics()

assert metrics["submitted"] == 90
assert metrics["dispatched"] == 90
assert metrics["delivered"] == 90
assert metrics["dropped"] == 0
assert metrics["queued"] == 0
assert metrics["in_flight"] == 0

received = sum(
    len(network.receive(drone_id))
    for drone_id in range(1, 11)
)

assert received == 90

assert (
    metrics["delivered"]
    + metrics["dropped"]
    + metrics["queued"]
    + metrics["in_flight"]
) == metrics["submitted"]

passed("Complete 90-packet network accounting")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "benchmark_metrics": metrics,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/scheduled_network_report.json"
).write_text(
    json.dumps(report, indent=2)
)

print("\n" + "=" * 60)
print("ALL TEN SCHEDULED NETWORK TESTS PASSED")
print("=" * 60)

for key, value in metrics.items():

    print(f"{key}: {value}")

print("Report: data/scheduled_network_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
