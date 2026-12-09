import json
import time
import math

from pathlib import Path

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()

converter = CoordinateConverter(
    47.3979709,
    8.5461636
)

engine = UnifiedMissionEngine(
    converter,
    reference_altitude=488.218,
    mission_altitude=10.0,
    minimum_separation=5.0
)

results = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


print("=" * 60)
print("SWARMSIM AI - UNIFIED AUTONOMOUS MISSION")
print("=" * 60)

try:

    # TEST 1: INITIALIZATION

    assert engine.phase == "IDLE"
    assert len(engine.sim.states) == 10
    assert len(engine.mappers) == 10
    assert len(engine.maps) == 10

    passed("Unified subsystem initialization")


    # TEST 2: INVALID PHASE TRANSITION

    try:

        engine.transition("COMPLETED")

    except RuntimeError:

        pass

    else:

        raise AssertionError(
            "Invalid transition accepted"
        )

    assert engine.phase == "IDLE"

    passed("Invalid mission transition rejection")


    # TEST 3: PREFLIGHT

    engine.preflight()

    assert engine.phase == "PREFLIGHT"

    assert engine.safety_check()["approved"]

    passed("Ten-drone preflight validation")


    # TEST 4: COORDINATED TAKEOFF

    engine.takeoff()

    assert engine.phase == "MAPPING"

    for state in engine.sim.states.values():

        assert state.armed
        assert not state.failed

        assert math.isclose(
            state.altitude,
            10.0,
            abs_tol=0.001
        )

    print(
        "Takeoff completed at:",
        engine.sim.simulation_time
    )

    passed("Coordinated ten-drone takeoff")


    # TEST 5: AIRBORNE SEPARATION

    separation = engine.sim.minimum_separation()

    assert separation >= 5.0

    print("Minimum separation:", separation)

    passed("Airborne separation validation")


    # TEST 6: COLLECTIVE LIDAR SCANNING

    scans = engine.scan_swarm()

    assert len(scans) == 10

    total_rays = sum(
        scan["ray_count"]
        for scan in scans
    )

    total_observations = sum(
        scan["new_observations"]
        for scan in scans
    )

    total_hits = sum(
        scan["obstacle_hits"]
        for scan in scans
    )

    assert total_rays == 720
    assert total_observations > 0

    print("LiDAR rays:", total_rays)
    print("Obstacle hits:", total_hits)
    print("Observations:", total_observations)

    passed("Airborne collective LiDAR mapping")


    # TEST 7: MESH CONNECTIVITY

    assert engine.mesh.metrics()["connected"]

    passed("Airborne mesh connectivity")


    # TEST 8: LEADERLESS SYNCHRONIZATION

    synchronized = False

    for _ in range(200):

        report = engine.gossip.round()

        print(
            f"Round {report['round']} | "
            f"Completeness: "
            f"{report['observation_completeness_percent']:.2f}%"
        )

        if report["converged"]:

            synchronized = True

            break

    assert synchronized

    # Exercise the engine synchronization interface.

    sync_result = engine.synchronize_maps(
        max_rounds=1
    )

    assert sync_result["converged"]

    assert sync_result[
        "fully_synchronized_drones"
    ] == 10

    passed("Leaderless collective map synchronization")


    # TEST 9: MAP CONSISTENCY

    reference = engine.maps[1].snapshot()

    for local_map in engine.maps.values():

        assert (
            local_map.snapshot()
            == reference
        )

        assert len(
            local_map.observations
        ) == total_observations

    passed("Identical occupancy maps across ten drones")


    # TEST 10: COORDINATED LANDING

    engine.land()

    assert engine.phase == "COMPLETED"

    for state in engine.sim.states.values():

        assert not state.armed
        assert state.altitude <= 0.001
        assert not state.landing
        assert not state.failed

    passed("Coordinated landing and disarming")


    # TEST 11: COMPLETE MISSION LIFECYCLE

    transitions = [
        event["details"]["current"]
        for event in engine.events
        if event["event"] == "PHASE_CHANGED"
    ]

    assert transitions == [
        "PREFLIGHT",
        "TAKEOFF",
        "MAPPING",
        "LANDING",
        "COMPLETED"
    ]

    passed("Complete mission lifecycle validation")


    # TEST 12: FINAL SAFETY AND TELEMETRY

    assert engine.safety_check()["approved"]

    assert (
        engine.minimum_observed_separation
        >= 5.0
    )

    snapshot = engine.snapshot()

    assert len(snapshot["drones"]) == 10

    assert all(
        drone["connected"]
        and not drone["armed"]
        and not drone["in_air"]
        for drone in snapshot["drones"]
    )

    assert snapshot["communication"]["queued"] == 0

    assert snapshot["communication"]["in_flight"] == 0

    passed("Final safety and telemetry validation")


    # TEST 13: UNSAFE PREFLIGHT REJECTION

    unsafe_engine = UnifiedMissionEngine(
        converter,
        reference_altitude=488.218
    )

    unsafe_engine.sim.states[4].battery = 10.0

    try:

        unsafe_engine.run_mapping_mission()

    except RuntimeError:

        pass

    else:

        raise AssertionError(
            "Unsafe mission was accepted"
        )

    assert unsafe_engine.phase == "ABORTED"

    assert all(
        not state.armed
        and state.altitude == 0.0
        for state in unsafe_engine.sim.states.values()
    )

    passed("Unsafe preflight abort protection")


    # GENERATE EXPERIMENT REPORT

    report = {
        "status": "ALL_TESTS_PASSED",
        "tests_passed": len(results),
        "mission_status": engine.phase,
        "drone_count": 10,
        "total_lidar_rays": total_rays,
        "total_obstacle_hits": total_hits,
        "unique_observations": total_observations,
        "map_consistency_percent": 100.0,
        "minimum_separation_m":
            engine.minimum_observed_separation,
        "execution_time_s":
            time.monotonic() - started,
        "mission": snapshot,
        "tests": results
    }

    Path("data").mkdir(exist_ok=True)

    Path(
        "data/unified_mission_report.json"
    ).write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False
        )
    )

    print("\n" + "=" * 60)
    print("ALL THIRTEEN UNIFIED MISSION TESTS PASSED")
    print("=" * 60)

    print("Mission status:", engine.phase)
    print("Drones landed and disarmed: 10/10")
    print("LiDAR rays:", total_rays)
    print("Obstacle hits:", total_hits)
    print("Unique observations:", total_observations)
    print("Map consistency: 100%")
    print("Gossip rounds:", engine.gossip.rounds)

    print(
        "Minimum separation:",
        engine.minimum_observed_separation
    )

    print(
        "Flight simulation time:",
        engine.sim.simulation_time
    )

    print(
        "Network simulation time:",
        engine.network.clock
    )

    print("Map statistics:", engine.maps[1].metrics())

    print("Communication:", engine.network.metrics())

    print(
        "Execution time:",
        report["execution_time_s"]
    )

    print("Report: data/unified_mission_report.json")

except Exception as error:

    engine.abort(error)

    Path("data").mkdir(exist_ok=True)

    Path(
        "data/unified_mission_failure.json"
    ).write_text(
        json.dumps(
            engine.snapshot(),
            indent=2,
            default=str
        )
    )

    raise

finally:

    print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
