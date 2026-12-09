import json
import math
import time

from pathlib import Path

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.communication.incremental_gossip import (
    IncrementalGossip
)


started = time.monotonic()

engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218
)

gossip = IncrementalGossip(
    engine.maps,
    engine.mesh,
    engine.network,
    batch_size=250,
    advertisement_interval=2.0,
    dispatch_budget=20
)

results = []
history = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def tick(advertise=True):

    engine.step(0.1)

    result = gossip.tick(
        engine.sim.simulation_time,
        allow_advertisement=advertise
    )

    assert math.isclose(
        engine.sim.simulation_time,
        engine.network.clock,
        abs_tol=1e-9
    )

    assert result["dispatched_packets"] <= 20

    return result


def advance(seconds, advertise=True):

    for _ in range(round(seconds / 0.1)):

        tick(advertise)


def converge(label, timeout=180.0):

    deadline = (
        engine.sim.simulation_time + timeout
    )

    previous_round = -1

    while engine.sim.simulation_time < deadline:

        tick()

        if gossip.rounds != previous_round:

            metrics = gossip.metrics()

            previous_round = gossip.rounds

            history.append({
                "scenario": label,
                "simulation_time_s":
                    engine.sim.simulation_time,
                **metrics
            })

            print(
                f"{label} | "
                f"Round {gossip.rounds} | "
                f"Completeness: "
                f"{metrics['observation_completeness_percent']:.2f}%"
            )

        metrics = gossip.metrics()

        if (
            metrics["converged"]
            and gossip.pending_gossip() == 0
        ):

            return metrics

    raise TimeoutError(
        f"Synchronization timeout: {label}"
    )


print("=" * 60)
print("SWARMSIM AI - INCREMENTAL GOSSIP TEST")
print("=" * 60)


# TEST 1: INITIALIZATION

assert gossip.rounds == 0
assert gossip.tick_count == 0
assert gossip.pending_gossip() == 0

passed("Incremental controller initialization")


# TEST 2: SELECTIVE MESSAGE RECEPTION

engine.network.submit(
    1,
    2,
    "MISSION_COMMAND",
    {"command": "TEST_ONLY"},
    priority=3
)

advance(0.5, advertise=False)

messages = engine.network.receive(
    2,
    message_types="MISSION_COMMAND"
)

assert len(messages) == 1

assert messages[0]["payload"]["command"] == (
    "TEST_ONLY"
)

passed("Non-gossip mission message preservation")


# TEST 3: SHARED SIMULATION CLOCK

assert math.isclose(
    engine.network.clock,
    engine.sim.simulation_time,
    abs_tol=1e-9
)

passed("Shared flight and communication clock")


# TEST 4: INDEPENDENT LOCAL OBSERVATIONS

for drone_id, local_map in engine.maps.items():

    for col in range(20):

        local_map.observe(
            row=drone_id,
            col=col,
            occupied=(col % 4 == 0),
            confidence=0.8
        )

assert all(
    len(local_map.observations) == 20
    for local_map in engine.maps.values()
)

passed("Independent local map initialization")


# TEST 5: INCREMENTAL SYNCHRONIZATION

sync_started = engine.sim.simulation_time

metrics = converge("INITIAL_SYNC")

sync_duration = (
    engine.sim.simulation_time - sync_started
)

assert metrics["fully_synchronized_drones"] == 10

assert metrics["unique_online_observations"] == 200

assert metrics["converged"]

passed("Incremental ten-drone map convergence")


# TEST 6: IDENTICAL MAPS

reference = engine.maps[1].snapshot()

assert all(
    local_map.snapshot() == reference
    for local_map in engine.maps.values()
)

passed("Distributed occupancy map consistency")


# TEST 7: DISPATCH BUDGET

assert gossip.dispatched_packets <= (
    gossip.tick_count * gossip.dispatch_budget
)

passed("Per-tick packet dispatch budget")


# TEST 8: BLOCKING INTERFACE PROTECTION

for method in (gossip.flush, gossip.round):

    try:

        method()

    except RuntimeError:

        pass

    else:

        raise AssertionError(
            "Blocking operation was accepted"
        )

passed("Blocking gossip operations disabled")


# TEST 9: FAILURE DURING COMMUNICATION

engine.sim.inject_failure(4)

tick()

assert engine.mesh.metrics()["online_drones"] == 9

assert engine.mesh.metrics()["connected"]

for drone_id, local_map in engine.maps.items():

    if drone_id == 4:
        continue

    local_map.observe(
        row=30 + drone_id,
        col=0,
        occupied=False,
        confidence=0.8
    )

metrics = converge("DEGRADED_FLEET")

assert metrics["fully_synchronized_drones"] == 9

assert metrics["unique_online_observations"] == 209

assert len(engine.maps[4].observations) == 200

passed("Synchronization among surviving drones")


# TEST 10: RESTORED DRONE CATCH-UP

engine.sim.restore(4)

tick()

metrics = converge("RESTORED_FLEET")

assert metrics["fully_synchronized_drones"] == 10

assert len(engine.maps[4].observations) == 209

passed("Recovered drone map catch-up")


# TEST 11: NETWORK PARTITION

original_positions = {
    drone_id: (
        state.north,
        state.east
    )
    for drone_id, state
    in engine.sim.states.items()
}

group_a = [1, 2, 3, 4, 5]
group_b = [6, 7, 8, 9, 10]

positions = {
    1: (0, 10),
    2: (0, 20),
    3: (10, 10),
    4: (10, 20),
    5: (5, 15),
    6: (65, 100),
    7: (65, 110),
    8: (75, 100),
    9: (75, 110),
    10: (70, 105)
}

for drone_id, position in positions.items():

    state = engine.sim.states[drone_id]

    state.north, state.east = position

    state.target_north, state.target_east = position

tick()

assert engine.mesh.metrics()["partition_count"] == 2

for drone_id, local_map in engine.maps.items():

    local_map.observe(
        row=60 + drone_id,
        col=0,
        occupied=True,
        confidence=0.8
    )

advance(15.0)

assert not gossip.metrics()["converged"]

for drone_id in group_a:

    assert len(
        engine.maps[drone_id].observations
    ) == 214

for drone_id in group_b:

    assert len(
        engine.maps[drone_id].observations
    ) == 214

assert set(
    engine.maps[1].known_ids()
) != set(
    engine.maps[6].known_ids()
)

passed("Independent synchronization during partition")


# TEST 12: NETWORK RECONNECTION

for drone_id, position in original_positions.items():

    state = engine.sim.states[drone_id]

    state.north, state.east = position

    state.target_north, state.target_east = position

tick()

assert engine.mesh.metrics()["connected"]

metrics = converge("RECONNECTED_FLEET")

assert metrics["unique_online_observations"] == 219

assert metrics["fully_synchronized_drones"] == 10

reference = engine.maps[1].snapshot()

assert all(
    local_map.snapshot() == reference
    for local_map in engine.maps.values()
)

passed("Complete map reconciliation after reconnection")


# TEST 13: MONOTONIC CLOCK PROTECTION

try:

    gossip.tick(
        engine.sim.simulation_time - 1.0
    )

except ValueError:

    pass

else:

    raise AssertionError(
        "Backward clock accepted"
    )

passed("Backward clock rejection")


# TEST 14: FINAL COMMUNICATION ACCOUNTING

advance(2.0, advertise=False)

network_metrics = engine.network.metrics()

assert network_metrics["queued"] == 0

assert network_metrics["in_flight"] == 0

assert gossip.pending_gossip() == 0

assert network_metrics["submitted"] == (
    network_metrics["delivered"]
    + network_metrics["dropped"]
)

assert math.isclose(
    engine.network.clock,
    engine.sim.simulation_time,
    abs_tol=1e-9
)

passed("Final queue and packet accounting")


# GENERATE REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "initial_sync_duration_s": sync_duration,
    "simulation_time_s":
        engine.sim.simulation_time,
    "network_time_s":
        engine.network.clock,
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "gossip": gossip.metrics(),
    "communication": network_metrics,
    "execution_time_s":
        time.monotonic() - started,
    "history": history,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/incremental_gossip_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL FOURTEEN INCREMENTAL GOSSIP TESTS PASSED")
print("=" * 60)

print("Initial synchronization time:", sync_duration)
print("Gossip rounds:", gossip.rounds)
print("Simulation ticks:", gossip.tick_count)
print("Maximum queue depth:", gossip.maximum_queue_depth)
print("Deferred advertisement ticks:", gossip.deferred_rounds)
print("Final observations per drone:", len(engine.maps[1].observations))
print("Final map completeness: 100%")
print("Simulation time:", engine.sim.simulation_time)
print("Network time:", engine.network.clock)
print("Communication:", network_metrics)
print("Execution time:", report["execution_time_s"])
print("Report: data/incremental_gossip_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
