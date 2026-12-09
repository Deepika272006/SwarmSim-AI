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


started = time.monotonic()

engine = UnifiedMissionEngine(
    CoordinateConverter(
        47.3979709,
        8.5461636
    ),
    reference_altitude=488.218,
    continuous_mode=True
)

mapper = engine.continuous_mapper
gossip = engine.gossip

results = []
history = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def advance(seconds):

    for _ in range(round(seconds / 0.1)):

        engine.step(0.1)

        assert math.isclose(
            engine.sim.simulation_time,
            engine.network.clock,
            rel_tol=0,
            abs_tol=1e-9
        )


def capture(label):

    mapping = mapper.metrics()
    communication = gossip.metrics()

    entry = {
        "label": label,
        "simulation_time_s":
            engine.sim.simulation_time,
        "network_time_s":
            engine.network.clock,
        "scans": mapping["integrated"],
        "observations":
            communication["unique_online_observations"],
        "completeness":
            communication[
                "observation_completeness_percent"
            ],
        "online_drones":
            communication["online_drones"],
        "gossip_rounds": gossip.rounds,
        "pending_packets": gossip.pending_gossip()
    }

    history.append(entry)

    print(
        f"{label} | "
        f"Time: {entry['simulation_time_s']:.2f}s | "
        f"Scans: {entry['scans']} | "
        f"Completeness: {entry['completeness']:.2f}% | "
        f"Online: {entry['online_drones']}"
    )

    return entry


def safe_move(drone_id, north, east):

    state = engine.sim.states[drone_id]

    assert state.armed
    assert not state.failed
    assert not state.landing

    start = (
        state.north,
        state.east,
        state.altitude
    )

    target = (
        north,
        east,
        state.altitude
    )

    assert -20 <= north <= 100
    assert 0 <= east <= 150

    vector = tuple(
        b - a
        for a, b in zip(start, target)
    )

    length_squared = sum(
        value * value
        for value in vector
    )

    assert length_squared > 0

    # Continuous segment clearance against
    # stationary peers, including failed drones.

    for other_id, other in engine.sim.states.items():

        if other_id == drone_id:
            continue

        assert abs(
            other.target_north - other.north
        ) < 1e-6

        assert abs(
            other.target_east - other.east
        ) < 1e-6

        assert abs(
            other.target_altitude - other.altitude
        ) < 1e-6

        position = (
            other.north,
            other.east,
            other.altitude
        )

        fraction = sum(
            (p - s) * v
            for p, s, v in zip(
                position, start, vector
            )
        ) / length_squared

        fraction = max(
            0.0,
            min(1.0, fraction)
        )

        closest = tuple(
            s + fraction * v
            for s, v in zip(start, vector)
        )

        assert math.dist(
            position,
            closest
        ) >= engine.minimum_separation

    # Conservative obstacle clearance:
    # reject segments whose bounding boxes
    # intersect expanded building rectangles.

    buildings = [
        (35, 45, 15, 25),
        (60, 75, 40, 50),
        (40, 50, 80, 95)
    ]

    margin = 1.5

    n_min = min(start[0], target[0])
    n_max = max(start[0], target[0])

    e_min = min(start[1], target[1])
    e_max = max(start[1], target[1])

    for a, b, c, d in buildings:

        overlaps = (
            n_max >= a - margin
            and n_min <= b + margin
            and e_max >= c - margin
            and e_min <= d + margin
        )

        assert not overlaps

    engine.sim.goto(
        drone_id,
        north,
        east,
        state.altitude
    )


print("=" * 60)
print("SWARMSIM AI - INTEGRATED CONTINUOUS MISSION")
print("=" * 60)


# TEST 1: CONTINUOUS MODE INITIALIZATION

assert engine.continuous_mode
assert mapper is not None
assert gossip.metrics()["mode"] == "INCREMENTAL"

passed("Continuous mission initialization")


# TEST 2: PREFLIGHT AND TAKEOFF

engine.preflight()
engine.takeoff()

assert engine.phase == "MAPPING"

assert all(
    state.armed
    and abs(state.altitude - 10.0) < 0.001
    for state in engine.sim.states.values()
)

passed("Ten-drone continuous-mode takeoff")


# TEST 3: AUTOMATIC SCANNING

advance(0.1)

assert mapper.metrics()["integrated"] == 10
assert mapper.metrics()["total_rays"] == 720

capture("AUTOMATIC_INITIAL_MAPPING")

passed("Automatic airborne distributed perception")


# TEST 4: AUTOMATIC GOSSIP

assert gossip.rounds >= 1
assert gossip.dispatched_packets > 0

advance(1.0)

assert gossip.stats[
    "observations_integrated"
] > 0

capture("AUTOMATIC_COMMUNICATION")

passed("Automatic incremental map exchange")


# TEST 5: MANUAL SCAN DUPLICATION PROTECTION

before = mapper.metrics()["integrated"]

reports = engine.scan_swarm()

assert len(reports) == 0
assert mapper.metrics()["integrated"] == before

passed("Manual and automatic scan duplication protection")


# TEST 6: MOVEMENT WITH CONCURRENT MAPPING

engine.transition("EXPLORATION")

state = engine.sim.states[4]

safe_move(
    4,
    state.north + 2.0,
    state.east
)

advance(1.0)

assert mapper.scan_counts[4] == 2
assert mapper.metrics()["integrated"] == 11

capture("MOVING_DRONE_MAPPING")

passed("Automatic mapping during controlled movement")


# TEST 7: FAILURE AND AUTOMATIC ROLE RECOVERY

engine.sim.inject_failure(6)

advance(0.1)

assert engine.sim.agents[6].task == "UNAVAILABLE"
assert engine.sim.agents[10].role == "RELAY"

assert engine.mesh.metrics()["online_drones"] == 9
assert engine.mesh.metrics()["connected"]

capture("RELAY_FAILURE")

passed("Concurrent role recovery and communication")


# TEST 8: FAILED DRONE SCAN SUPPRESSION

failed_scan_count = mapper.scan_counts[6]

advance(2.0)

assert mapper.scan_counts[6] == failed_scan_count

passed("Unavailable drone mapping suppression")


# TEST 9: RESTORATION AND STABILIZATION

engine.sim.restore(6)

advance(0.1)

assert engine.sim.agents[6].task == (
    "RECOVERY_STABILIZATION"
)

assert engine.sim.agents[10].role == "RELAY"

capture("DRONE_RESTORED")

passed("Recovered drone stabilization")


# TEST 10: REINTEGRATION

advance(10.1)

assert engine.sim.agents[10].role == "RESERVE"
assert engine.sim.agents[6].role == "RELAY"

assert engine.mesh.metrics()["online_drones"] == 10

capture("ROLE_REINTEGRATED")

passed("Automatic role reintegration during mapping")


# TEST 11: RECOVERED DRONE RESUMES MAPPING

state = engine.sim.states[6]

safe_move(
    6,
    state.north,
    state.east + 2.0
)

advance(1.0)

assert mapper.scan_counts[6] == 2
assert mapper.metrics()["integrated"] == 12

capture("RECOVERED_DRONE_MAPPING")

passed("Recovered drone resumes adaptive perception")


# TEST 12: COMPLETE SHARED-CLOCK CONVERGENCE

sync_started = engine.sim.simulation_time

metrics = engine.synchronize_maps(
    max_rounds=200
)

sync_duration = (
    engine.sim.simulation_time - sync_started
)

assert metrics["converged"]
assert metrics["fully_synchronized_drones"] == 10
assert gossip.pending_gossip() == 0

assert math.isclose(
    engine.sim.simulation_time,
    engine.network.clock,
    rel_tol=0,
    abs_tol=1e-9
)

capture("MAP_CONVERGED")

passed("Full LiDAR map convergence using shared clock")


# TEST 13: IDENTICAL MAPS AND EVIDENCE

reference = engine.maps[1].snapshot()
reference_ids = engine.maps[1].known_ids()

assert all(
    local_map.snapshot() == reference
    and local_map.known_ids() == reference_ids
    for local_map in engine.maps.values()
)

assert len(reference_ids) == (
    mapper.metrics()["new_observations"]
)

passed("Identical distributed maps and evidence accounting")


# TEST 14: COORDINATED LANDING

scans_before_landing = mapper.metrics()["integrated"]

engine.land()

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

assert mapper.metrics()["integrated"] == (
    scans_before_landing
)

passed("Coordinated landing without additional scans")


# TEST 15: FINAL COMMUNICATION ACCOUNTING

network = engine.network.metrics()

assert network["queued"] == 0
assert network["in_flight"] == 0

assert gossip.pending_gossip() == 0

assert network["submitted"] == (
    network["delivered"]
    + network["dropped"]
)

assert math.isclose(
    engine.sim.simulation_time,
    engine.network.clock,
    rel_tol=0,
    abs_tol=1e-9
)

passed("Final shared-clock communication accounting")


# TEST 16: FINAL SAFETY AND MISSION METRICS

snapshot = engine.snapshot()

assert snapshot["operating_mode"] == "CONTINUOUS"

assert engine.minimum_observed_separation >= 5.0

assert snapshot["roles"]["role_recoveries"] == 1
assert snapshot["roles"]["role_reintegrations"] == 1

assert all(
    deficit == 0
    for deficit in snapshot[
        "roles"
    ]["role_deficits"].values()
)

assert snapshot[
    "continuous_mapping"
]["integrated"] == 12

assert len(engine.scan_reports) == 12

capture("MISSION_COMPLETED")

passed("Final safety and integrated mission validation")


# SAVE EXPERIMENT REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "tests_passed": len(results),
    "execution_time_s":
        time.monotonic() - started,
    "final_synchronization_wait_s":
        sync_duration,
    "clock_difference_s": abs(
        engine.sim.simulation_time
        - engine.network.clock
    ),
    "history": history,
    "tests": results,
    "mission": snapshot
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/integrated_continuous_mission_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL SIXTEEN CONTINUOUS MISSION TESTS PASSED")
print("=" * 60)

print("Mission status:", engine.phase)
print("Operating mode:", snapshot["operating_mode"])
print("Drones landed and disarmed: 10/10")
print("Adaptive scans:", mapper.metrics()["integrated"])
print("LiDAR rays:", mapper.metrics()["total_rays"])
print("Unique observations:", len(reference_ids))
print("Map completeness: 100%")
print("Map coverage:", engine.maps[1].metrics()["coverage_percent"])
print("Gossip rounds:", gossip.rounds)
print("Role recoveries:", snapshot["roles"]["role_recoveries"])
print("Role reintegrations:", snapshot["roles"]["role_reintegrations"])
print("Minimum separation:", engine.minimum_observed_separation)
print("Flight simulation time:", engine.sim.simulation_time)
print("Network simulation time:", engine.network.clock)
print("Clock difference:", report["clock_difference_s"])
print("Communication:", network)
print("Execution time:", report["execution_time_s"])
print("Report: data/integrated_continuous_mission_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
