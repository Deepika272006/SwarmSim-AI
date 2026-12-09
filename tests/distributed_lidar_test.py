import json
import math
import time

from pathlib import Path

from backend.app.mapping.virtual_environment import (
    VirtualEnvironment
)

from backend.app.communication.distributed_lidar import (
    DistributedLiDARMapper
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


started = time.monotonic()

environment = VirtualEnvironment()

sim = LightweightSimulator(
    TestConverter(),
    488.218
)

mesh = MeshNetwork(15.0)

network = ScheduledNetwork(
    mesh,
    seed=42,
    loss_factor=0.0
)

mappers = {
    drone_id: DistributedLiDARMapper(
        drone_id,
        environment
    )
    for drone_id in range(1, 11)
}

results = []
scan_reports = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


print("=" * 60)
print("SWARMSIM AI - DISTRIBUTED LIDAR TEST")
print("=" * 60)


# TEST 1: INDEPENDENT SENSOR INITIALIZATION

assert len(mappers) == 10

assert len({
    id(mapper.local_map)
    for mapper in mappers.values()
}) == 10

passed("Ten independent LiDAR mapping systems")


# TEST 2: CONTROLLED SCANNING FORMATION

positions = {
    1: (15, 10),
    2: (15, 20),
    3: (15, 30),
    4: (25, 10),
    5: (25, 20),
    6: (25, 30),
    7: (35, 5),
    8: (35, 35),
    9: (45, 5),
    10: (45, 35)
}

for drone_id, position in positions.items():

    state = sim.states[drone_id]

    state.north, state.east = position

    state.target_north = state.north
    state.target_east = state.east

    assert not environment.is_occupied(
        *position
    )

assert sim.minimum_separation() >= 5.0

topology = mesh.update(sim.states)

assert topology["connected"]

passed("Connected obstacle-free scanning formation")


# TEST 3: TEN-DRONE LIDAR SCANNING

for drone_id, mapper in mappers.items():

    north, east = positions[drone_id]

    report = mapper.scan(
        north,
        east,
        scan_id="INITIAL_SCAN"
    )

    assert report["status"] == "SCAN_INTEGRATED"

    assert report["ray_count"] == 72

    assert report["new_observations"] > 0

    assert (
        report["new_observations"]
        == report["updated_cells"]
    )

    scan_reports.append(report)

    print(
        f"D{drone_id:02d} | "
        f"Rays: {report['ray_count']} | "
        f"Hits: {report['obstacle_hits']} | "
        f"Observations: "
        f"{report['new_observations']}"
    )

total_rays = sum(
    report["ray_count"]
    for report in scan_reports
)

assert total_rays == 720

passed("Complete ten-drone LiDAR scanning")


# TEST 4: OBSTACLE DETECTION

total_hits = sum(
    report["obstacle_hits"]
    for report in scan_reports
)

assert total_hits > 0

assert any(
    report["occupied_cells"] > 0
    for report in scan_reports
)

print("Total obstacle hits:", total_hits)

passed("Virtual building detection")


# TEST 5: FREE-SPACE DETECTION

assert all(
    report["free_cells"] > 0
    for report in scan_reports
)

passed("LiDAR free-space extraction")


# TEST 6: DUPLICATE SCAN REJECTION

mapper = mappers[1]

before = mapper.local_map.snapshot()

count_before = len(
    mapper.local_map.observations
)

duplicate = mapper.scan(
    *positions[1],
    scan_id="INITIAL_SCAN"
)

assert duplicate["status"] == "DUPLICATE_SCAN"

assert duplicate["new_observations"] == 0

assert mapper.local_map.snapshot() == before

assert len(
    mapper.local_map.observations
) == count_before

passed("Duplicate LiDAR scan rejection")


# TEST 7: INVALID SENSOR POSITION REJECTION

invalid_positions = [
    (float("nan"), 10),
    (500, 500),
    (40, 20)
]

for position in invalid_positions:

    try:

        mapper.scan(*position)

    except ValueError:

        pass

    else:

        raise AssertionError(
            "Invalid scan position accepted"
        )

passed("Invalid and obstructed position rejection")


# TEST 8: UNIQUE OBSERVATION IDENTITIES

all_ids = []

for mapper in mappers.values():

    all_ids.extend(
        mapper.local_map.known_ids()
    )

assert len(all_ids) == len(set(all_ids))

expected_observations = len(all_ids)

print(
    "Unique swarm observations:",
    expected_observations
)

passed("Globally unique LiDAR observations")


# Synchronization helper.
# Uses bounded observation batches.

def synchronize(source, destination):

    source_map = mappers[source].local_map

    destination_map = (
        mappers[destination].local_map
    )

    total_added = 0

    for _ in range(1000):

        payload = source_map.export_missing(
            destination_map.known_ids(),
            limit=250
        )

        if not payload["observations"]:

            return total_added

        network.submit(
            source,
            destination,
            "LIDAR_MAP_UPDATE",
            payload,
            priority=0
        )

        network.dispatch()

        network.advance(
            network.clock + 1.0
        )

        messages = network.receive(
            destination
        )

        assert len(messages) == 1

        result = destination_map.merge(
            messages[0]["payload"]
        )

        assert result["added"] > 0

        total_added += result["added"]

    raise RuntimeError(
        "Synchronization iteration limit"
    )


# TEST 9: MULTI-HOP SENSOR DATA EXCHANGE

route = mesh.route(1, 10)

assert route is not None

assert route["hops"] > 1

added = synchronize(1, 10)

assert added > 0

print("Multi-hop route:", route["path"])
print("Transferred observations:", added)

passed("Multi-hop LiDAR observation exchange")


# TEST 10: COMPLETE COLLECTIVE MAP FUSION

for source in range(2, 11):

    synchronize(source, 1)

reference_map = mappers[1].local_map

assert len(
    reference_map.observations
) == expected_observations

for destination in range(2, 11):

    synchronize(1, destination)

    print(
        f"D{destination:02d} synchronized | "
        f"Observations: "
        f"{len(mappers[destination].local_map.observations)}"
    )

passed("Complete collective LiDAR map fusion")


# TEST 11: TEN-DRONE MAP CONSISTENCY

reference = reference_map.snapshot()

for mapper in mappers.values():

    assert mapper.local_map.snapshot() == reference

    assert len(
        mapper.local_map.observations
    ) == expected_observations

passed("Identical occupancy maps across ten drones")


# TEST 12: FINAL OCCUPANCY VALIDATION

metrics = reference_map.metrics()

assert metrics["occupied_cells"] > 0
assert metrics["free_cells"] > 0

assert metrics["coverage_percent"] > 0

assert all(
    math.isfinite(value)
    and 0 <= value <= 1
    for value in reference.values()
)

communication = network.metrics()

assert communication["dropped"] == 0

assert communication["queued"] == 0

assert communication["in_flight"] == 0

passed("Final collective occupancy validation")


report = {
    "status": "ALL_TESTS_PASSED",
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "sensor": "SYNTHETIC_2D_LIDAR",
    "tests_passed": len(results),
    "drone_count": 10,
    "total_rays": total_rays,
    "total_obstacle_hits": total_hits,
    "unique_observations": expected_observations,
    "map_consistency_percent": 100.0,
    "map_metrics": metrics,
    "communication_metrics": communication,
    "scan_reports": scan_reports,
    "synchronized_map": reference,
    "execution_time_s": time.monotonic() - started,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/distributed_lidar_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL TWELVE DISTRIBUTED LIDAR TESTS PASSED")
print("=" * 60)

print("Drones synchronized: 10/10")
print("Total LiDAR rays:", total_rays)
print("Total obstacle hits:", total_hits)
print("Unique observations:", expected_observations)
print("Map consistency: 100%")

for key, value in metrics.items():

    print(f"{key}: {value}")

print("Communication:", communication)

print(
    "Execution time:",
    report["execution_time_s"]
)

print("Report: data/distributed_lidar_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
