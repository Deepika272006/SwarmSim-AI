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


class TestConverter:

    def local_to_global(self, north, east):
        return north, east


sim = LightweightSimulator(
    TestConverter(),
    488.218
)

mesh = MeshNetwork(
    communication_range=15.0
)

results = []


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
print("SWARMSIM AI - ADAPTIVE MESH NETWORK TEST")
print("=" * 60)


# TEST 1: INITIALIZATION

initial = mesh.update(sim.states)

assert initial["online_drones"] == 10
assert initial["connected"]
assert initial["reachable_pairs"] == 45

print("Initial metrics:", initial)

passed("Ten-drone network initialization")


# TEST 2: NEIGHBOUR DISCOVERY

for drone_id in sim.states:

    neighbours = mesh.neighbours(drone_id)

    assert neighbours

    for neighbour in neighbours:

        assert drone_id in mesh.neighbours(
            neighbour
        )

    print(
        f"D{drone_id:02d}",
        "Neighbours:", neighbours
    )

passed("Bidirectional neighbour discovery")


# TEST 3: MULTI-HOP ROUTING

multi_hop_routes = []

for source in sim.states:

    for destination in sim.states:

        if source >= destination:
            continue

        route = mesh.route(
            source,
            destination
        )

        assert route is not None
        assert route["path"][0] == source
        assert route["path"][-1] == destination

        if route["hops"] > 1:

            multi_hop_routes.append(route)

assert multi_hop_routes

print("Multi-hop example:", multi_hop_routes[0])

passed("Multi-hop route discovery")


# TEST 4: LINK QUALITY

for first, second, link in mesh.graph.edges(
    data=True
):

    assert 0.5 <= link["quality"] <= 1.0
    assert link["distance"] <= 15.0

    expected = 1.0 / (
        1.0 + (link["distance"] / 15.0) ** 2
    )

    assert math.isclose(
        link["quality"],
        expected
    )

passed("Distance-dependent link quality")


# TEST 5: DRONE FAILURE

sim.inject_failure(4)

failure_metrics = mesh.update(sim.states)

assert failure_metrics["online_drones"] == 9
assert 4 not in mesh.graph
assert mesh.route(1, 4) is None

print("After D04 failure:", failure_metrics)

passed("Failed drone removal")


# TEST 6: AUTOMATIC REROUTING

# Controlled diamond topology:
#
#        D02
#       /   \
#     D01   D04
#       \   /
#        D03

controlled = {
    1: node(0, 10),
    2: node(10, 15),
    3: node(10, 0),
    4: node(20, 10)
}

mesh.update(controlled)

original_route = mesh.route(1, 4)

assert original_route["path"] == [1, 2, 4]

controlled[2].failed = True

mesh.update(controlled)

alternative_route = mesh.route(1, 4)

assert alternative_route is not None

assert alternative_route["path"] == [
    1, 3, 4
]

print("Original route:", original_route)
print("Alternative route:", alternative_route)

passed("Automatic route recovery")


# TEST 7: NETWORK PARTITION

controlled[3].failed = True

partition_metrics = mesh.update(controlled)

assert not partition_metrics["connected"]
assert partition_metrics["partition_count"] == 2

assert mesh.route(1, 4) is None

print("Partitions:", mesh.partitions())

passed("Network partition detection")


# TEST 8: NETWORK RESTORATION

controlled[3].failed = False

mesh.update(controlled)

assert mesh.metrics()["connected"]
assert mesh.critical_relays() == [3]

sim.restore(4)

restored = mesh.update(sim.states)

assert restored["online_drones"] == 10
assert restored["connected"]
assert restored["reachable_pairs"] == 45

passed("Network restoration and relay detection")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "communication_range_m": 15.0,
    "initial_network": initial,
    "failure_network": failure_metrics,
    "original_route": original_route,
    "alternative_route": alternative_route,
    "partition_network": partition_metrics,
    "restored_network": restored,
    "tests": results,
    "topology": mesh.export_topology()
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/mesh_network_report.json"
).write_text(
    json.dumps(report, indent=2)
)

print("\n" + "=" * 60)
print("ALL EIGHT MESH NETWORK TESTS PASSED")
print("=" * 60)

print("Initial links:", initial["communication_links"])

print(
    "Initial reachability:",
    initial["pair_reachability_percent"]
)

print(
    "Restored reachability:",
    restored["pair_reachability_percent"]
)

print("Report: data/mesh_network_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
