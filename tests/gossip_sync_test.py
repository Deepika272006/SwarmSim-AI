import json
import time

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

from backend.app.communication.gossip_sync import (
    GossipSynchronizer
)

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
)


class TestConverter:

    def local_to_global(self, north, east):
        return north, east


started = time.monotonic()

sim = LightweightSimulator(
    TestConverter(),
    488.218
)

mesh = MeshNetwork(15.0)

mesh.update(sim.states)

network = ScheduledNetwork(
    mesh,
    seed=42,
    loss_factor=0.5,
    max_retries=1
)

maps = {
    drone_id: DistributedMap(drone_id)
    for drone_id in range(1, 11)
}

gossip = GossipSynchronizer(
    maps,
    mesh,
    network,
    batch_size=25
)

results = []
history = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def converge(label, max_rounds=100):

    for _ in range(max_rounds):

        report = gossip.round()

        history.append({
            "phase": label,
            **report
        })

        print(
            f"{label} | "
            f"Round {report['round']} | "
            f"Completeness: "
            f"{report['observation_completeness_percent']:.2f}% | "
            f"New observations: "
            f"{report['new_observations']}"
        )

        if report["converged"]:

            return report

    raise AssertionError(
        f"Convergence failed: {label}"
    )


def verify_maps(drone_ids, expected):

    reference = maps[drone_ids[0]].snapshot()

    for drone_id in drone_ids:

        assert len(
            maps[drone_id].observations
        ) == expected

        assert (
            maps[drone_id].snapshot()
            == reference
        )


print("=" * 60)
print("SWARMSIM AI - DECENTRALIZED GOSSIP TEST")
print("=" * 60)


# TEST 1: INDEPENDENT OBSERVATIONS

for drone_id, local_map in maps.items():

    for col in range(20):

        local_map.observe(
            row=drone_id,
            col=col,
            occupied=(col % 4 == 0)
        )

assert all(
    len(local_map.observations) == 20
    for local_map in maps.values()
)

passed("Independent local observations")


# TEST 2: INITIAL NETWORK CONNECTIVITY

assert mesh.metrics()["connected"]

passed("Initial mesh connectivity")


# TEST 3: LEADERLESS CONVERGENCE

initial = gossip.metrics()

assert initial[
    "observation_completeness_percent"
] == 10.0

initial_recovery = converge(
    "INITIAL_SYNC"
)

verify_maps(list(range(1, 11)), 200)

passed("Leaderless ten-drone convergence")


# TEST 4: DUPLICATE PROTECTION

before = {
    drone_id: local_map.snapshot()
    for drone_id, local_map in maps.items()
}

for _ in range(3):

    report = gossip.round()

    assert report["new_observations"] == 0

for drone_id, local_map in maps.items():

    assert local_map.snapshot() == before[drone_id]

passed("Repeated gossip preserves map evidence")


# TEST 5: NETWORK PARTITION

original_positions = {
    drone_id: (
        state.north,
        state.east
    )
    for drone_id, state in sim.states.items()
}

partition_positions = {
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

for drone_id, position in partition_positions.items():

    state = sim.states[drone_id]

    state.north, state.east = position

    state.target_north = state.north
    state.target_east = state.east

partition = mesh.update(sim.states)

assert partition["partition_count"] == 2

group_a = [1, 2, 5, 6, 7]
group_b = [3, 4, 8, 9, 10]

print("Partitions:", partition["partitions"])

passed("Controlled network partition")


# TEST 6: INDEPENDENT PARTITION MAPPING

for drone_id in maps:

    for col in range(5):

        maps[drone_id].observe(
            row=drone_id + 30,
            col=col,
            occupied=(col % 2 == 0)
        )

for _ in range(30):

    report = gossip.round()

    history.append({
        "phase": "PARTITIONED",
        **report
    })

    if all(
        len(local_map.observations) == 225
        for local_map in maps.values()
    ):

        break

verify_maps(group_a, 225)
verify_maps(group_b, 225)

assert maps[1].snapshot() != maps[3].snapshot()

assert not gossip.metrics()["converged"]

print("Observations in each partition: 225")

passed("Independent partition synchronization")


# TEST 7: NO CROSS-PARTITION LEAKAGE

assert maps[1].probability(33, 0) == 0.5

assert maps[3].probability(31, 0) == 0.5

passed("Partition isolation preserved")


# TEST 8: AUTOMATIC RECONNECTION

for drone_id, position in original_positions.items():

    state = sim.states[drone_id]

    state.north, state.east = position

    state.target_north = state.north
    state.target_east = state.east

mesh.update(sim.states)

assert mesh.metrics()["connected"]

recovery_start = gossip.rounds

recovered = converge(
    "PARTITION_RECOVERY"
)

recovery_rounds = (
    gossip.rounds - recovery_start
)

verify_maps(list(range(1, 11)), 250)

print("Recovery rounds:", recovery_rounds)

passed("Automatic post-partition convergence")


# TEST 9: REMOVE DRONE 01

sim.inject_failure(1)

mesh.update(sim.states)

assert 1 not in mesh.graph

assert mesh.metrics()["online_drones"] == 9

assert mesh.metrics()["connected"]

passed("Synchronization without drone 01")


# TEST 10: CONTINUED LEADERLESS MAPPING

for drone_id in range(2, 11):

    maps[drone_id].observe(
        row=drone_id + 60,
        col=0,
        occupied=True
    )

converge("D01_UNAVAILABLE")

verify_maps(list(range(2, 11)), 259)

assert len(maps[1].observations) == 250

passed("Continued mapping without drone 01")


# TEST 11: REINTEGRATION

sim.restore(1)

mesh.update(sim.states)

converge("D01_REINTEGRATION")

verify_maps(list(range(1, 11)), 259)

passed("Automatic reintegration synchronization")


# TEST 12: FINAL MAP CONSISTENCY

final = gossip.metrics()

assert final["converged"]

assert final["fully_synchronized_drones"] == 10

assert final[
    "observation_completeness_percent"
] == 100.0

communication = network.metrics()

assert communication["queued"] == 0

assert communication["in_flight"] == 0

passed("Final decentralized map consistency")


report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "protocol": "ROUND_BASED_GOSSIP",
    "configured_loss_factor": 0.5,
    "partition_recovery_rounds": recovery_rounds,
    "final_gossip_metrics": final,
    "communication_metrics": communication,
    "map_metrics": maps[1].metrics(),
    "history": history,
    "execution_time_s": time.monotonic() - started,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/gossip_sync_report.json"
).write_text(
    json.dumps(report, indent=2, allow_nan=False)
)

print("\n" + "=" * 60)
print("ALL TWELVE GOSSIP SYNCHRONIZATION TESTS PASSED")
print("=" * 60)

print("Synchronized drones: 10/10")
print("Unique observations: 259")
print("Map consistency: 100%")
print("Total gossip rounds:", gossip.rounds)
print("Partition recovery rounds:", recovery_rounds)
print("Gossip metrics:", final)
print("Communication:", communication)
print("Execution time:", report["execution_time_s"])
print("Report: data/gossip_sync_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
