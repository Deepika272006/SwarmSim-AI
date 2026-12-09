import json
import math

from pathlib import Path

from backend.app.communication.distributed_map import (
    DistributedMap
)

from backend.app.communication.mesh_network import (
    MeshNetwork
)

from backend.app.communication.scheduled_network import (
    ScheduledNetwork
)

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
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

network = ScheduledNetwork(
    mesh,
    seed=42,
    loss_factor=0.0
)

maps = {
    drone_id: DistributedMap(drone_id)
    for drone_id in range(1, 11)
}

results = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def synchronize(source, destination, limit=100):

    payload = maps[source].export_missing(
        maps[destination].known_ids(),
        limit=limit
    )

    if not payload["observations"]:
        return 0

    network.submit(
        source,
        destination,
        "MAP_UPDATE",
        payload,
        priority=0
    )

    network.dispatch()

    network.advance(network.clock + 1.0)

    added = 0

    for message in network.receive(destination):

        assert message["message_type"] == "MAP_UPDATE"

        result = maps[destination].merge(
            message["payload"]
        )

        added += result["added"]

    return added


print("=" * 60)
print("SWARMSIM AI - DISTRIBUTED MAP TEST")
print("=" * 60)


# TEST 1: INDEPENDENT LOCAL MAPS

assert len(maps) == 10

for drone_id, local_map in maps.items():

    assert local_map.metrics()[
        "unique_observations"
    ] == 0

    assert local_map.probability(0, 0) == 0.5

passed("Ten independent local maps")


# TEST 2: LOCAL SENSOR OBSERVATIONS

for drone_id, local_map in maps.items():

    for col in range(20):

        local_map.observe(
            row=drone_id,
            col=col,
            occupied=(col % 4 == 0),
            confidence=0.8
        )

assert sum(
    len(local_map.observations)
    for local_map in maps.values()
) == 200

passed("Independent local observation collection")


# TEST 3: BAYESIAN OCCUPANCY FUSION

test_map = DistributedMap(99)

test_map.observe(10, 10, True, 0.8)

assert math.isclose(
    test_map.probability(10, 10),
    0.8
)

test_map.observe(10, 10, True, 0.8)

assert math.isclose(
    test_map.probability(10, 10),
    16 / 17
)

print(
    "Repeated occupied evidence:",
    test_map.probability(10, 10)
)

passed("Bayesian occupancy evidence fusion")


# TEST 4: CONFLICTING SENSOR EVIDENCE

conflict_map = DistributedMap(98)

conflict_map.observe(10, 10, True, 0.8)

conflict_map.observe(10, 10, False, 0.8)

assert math.isclose(
    conflict_map.probability(10, 10),
    0.5
)

passed("Conflicting observation fusion")


# TEST 5: MULTI-HOP MAP EXCHANGE

added = synchronize(1, 3)

assert added == 20

assert len(maps[3].observations) == 40

assert math.isclose(
    maps[3].probability(1, 0),
    0.8
)

passed("Multi-hop map observation exchange")


# TEST 6: DUPLICATE PREVENTION

payload = maps[1].export_missing([])

before = maps[3].snapshot()

result = maps[3].merge(payload)

assert result["added"] == 0

assert result["duplicates"] == 20

assert maps[3].snapshot() == before

passed("Duplicate observation rejection")


# TEST 7: COMPLETE TEN-DRONE SYNCHRONIZATION

# Gather observations through drone 1.

for source in range(2, 11):

    synchronize(source, 1)

assert len(maps[1].observations) == 200

# Distribute missing observations in batches.

for destination in range(2, 11):

    while (
        set(maps[destination].known_ids())
        != set(maps[1].known_ids())
    ):

        added = synchronize(1, destination)

        assert added > 0

reference = maps[1].snapshot()

for local_map in maps.values():

    assert len(local_map.observations) == 200

    assert local_map.snapshot() == reference

print("Synchronized observations per drone: 200")

passed("Complete ten-drone map consistency")


# TEST 8: INDEPENDENT MAPPING DURING FAILURE

sim.inject_failure(4)

mesh.update(sim.states)

maps[1].observe(50, 50, True)

maps[4].observe(60, 60, False)

assert maps[1].probability(60, 60) == 0.5

assert maps[4].probability(50, 50) == 0.5

added = synchronize(1, 4)

assert added == 0

assert network.metrics()["dropped"] >= 1

passed("Independent mapping during disconnection")


# TEST 9: POST-FAILURE MAP RECOVERY

sim.restore(4)

mesh.update(sim.states)

assert synchronize(4, 1) == 1

assert synchronize(1, 4) == 1

assert maps[1].snapshot() == maps[4].snapshot()

for destination in range(2, 11):

    synchronize(1, destination)

for local_map in maps.values():

    assert len(local_map.observations) == 202

    assert local_map.snapshot() == maps[1].snapshot()

print("Recovered observations per drone: 202")

passed("Post-failure distributed map convergence")


# TEST 10: INVALID OBSERVATION REJECTION

invalid_map = DistributedMap(97)

try:

    invalid_map.observe(500, 10, True)

except ValueError:

    pass

else:

    raise AssertionError("Invalid row accepted")

assert len(invalid_map.observations) == 0

passed("Invalid map observation rejection")


# TEST 11: CONFLICTING IDENTITY REJECTION

payload = maps[1].export_missing([])

payload["observations"][0]["occupied"] = (
    not payload["observations"][0]["occupied"]
)

before = maps[2].snapshot()

try:

    maps[2].merge(payload)

except ValueError:

    pass

else:

    raise AssertionError(
        "Conflicting observation identity accepted"
    )

assert maps[2].snapshot() == before

passed("Conflicting observation identity rejection")


# TEST 12: FINAL SWARM MAP CONSISTENCY

reference = maps[1].snapshot()

assert all(
    local_map.snapshot() == reference
    for local_map in maps.values()
)

metrics = maps[1].metrics()

assert metrics["observed_cells"] == 202

assert metrics["occupied_cells"] == 51

assert metrics["free_cells"] == 151

assert metrics["unobserved_cells"] == 39798

passed("Final distributed occupancy consistency")


report = {
    "status": "ALL_TESTS_PASSED",
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "tests_passed": len(results),
    "drone_count": 10,
    "unique_swarm_observations": 202,
    "map_consistency_percent": 100.0,
    "map_metrics": [
        local_map.metrics()
        for local_map in maps.values()
    ],
    "communication_metrics": network.metrics(),
    "synchronized_map": reference,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/distributed_map_report.json"
).write_text(
    json.dumps(report, indent=2, allow_nan=False)
)

print("\n" + "=" * 60)
print("ALL TWELVE DISTRIBUTED MAP TESTS PASSED")
print("=" * 60)

print("Synchronized drones: 10/10")
print("Unique observations: 202")
print("Map consistency: 100%")

for key, value in metrics.items():

    print(f"{key}: {value}")

print("Communication:", network.metrics())

print("Report: data/distributed_map_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
