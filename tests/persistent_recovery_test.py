import asyncio
import json
import time
from pathlib import Path
from backend.app.storage.checkpoint_store import CheckpointStore

from backend.app.mission.mission_coordinator import MissionCoordinator
from backend.app.mission.recoverable_mission import RecoverableMissionTracker
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mission.navigation_controller import NavigationController
from backend.app.swarm.replacement_selector import ReplacementSelector

from tests.two_drone_mission_test import (
    connect_drone,
    takeoff,
    land_drone
)


async def execute_waypoints(
    drone, drone_id, tracker,
    region_id, converter, altitude, store, mission_id, limit=None
):

    home = await asyncio.wait_for(
        anext(drone.telemetry.home()), 15
    )

    controller = NavigationController(
        drone, converter, home.absolute_altitude_m
    )

    region = tracker.regions[region_id]
    start = region["completed_waypoints"]

    remaining = tracker.get_remaining_waypoints(
        region_id, drone_id
    )

    if limit is not None:
        remaining = remaining[:limit]

    for index, waypoint in enumerate(remaining, start):

        print(
            f"\nD{drone_id:02d} | "
            f"{region_id} | Waypoint {index+1}/10"
        )

        await controller.goto_waypoint(
            waypoint["north"],
            waypoint["east"],
            altitude
        )

        tracker.complete_waypoint(
            region_id, drone_id, index
        )

        store.save(mission_id, tracker)

        print(f"CHECKPOINT SAVED: Waypoint {index+1}/10")

        print(f"CONFIRMED WAYPOINT {index+1}/10")


async def get_candidate(drone, converter):

    async def read(stream):
        return await asyncio.wait_for(anext(stream), 10)

    state, position, battery, health, armed, in_air = (
        await asyncio.gather(
            read(drone.core.connection_state()),
            read(drone.telemetry.position()),
            read(drone.telemetry.battery()),
            read(drone.telemetry.health()),
            read(drone.telemetry.armed()),
            read(drone.telemetry.in_air())
        )
    )

    north, east = converter.global_to_local(
        position.latitude_deg,
        position.longitude_deg
    )

    healthy = (
        state.is_connected
        and health.is_global_position_ok
        and health.is_home_position_ok
        and health.is_armable
    )

    return {
        "battery": battery.remaining_percent,
        "north": north,
        "east": east,
        "workload": 0,
        "health": "HEALTHY" if healthy else "UNHEALTHY",
        "available": not armed and not in_air,
        "telemetry_fresh": state.is_connected
    }


async def main():

    coordinator = MissionCoordinator()
    missions = coordinator.generate_missions()

    tracker = RecoverableMissionTracker(missions)
    selector = ReplacementSelector()

    store = CheckpointStore()

    mission_id = f"MISSION_{time.time_ns()}"

    store.save(mission_id, tracker)

    print(f"Mission ID: {mission_id}")
    print("Initial checkpoint saved")

    with open("simulation/configs/mission_origin.json") as f:
        origin = json.load(f)

    converter = CoordinateConverter(
        origin["latitude"], origin["longitude"]
    )

    drones = {}
    started = []

    region_id = "REGION_02"
    original = 2
    altitude = 13.0

    start_time = time.monotonic()

    try:

        print("CONNECTING ALL TEN DRONES")

        for drone_id in range(1, 11):

            drones[drone_id] = await asyncio.wait_for(
                connect_drone(drone_id), 90
            )

        print("\nALL TEN DRONES READY")

        print("\nPHASE 1: ORIGINAL MISSION")

        started.append(original)

        await takeoff(
            drones[original], original, altitude
        )

        await execute_waypoints(
            drones[original], original,
            tracker, region_id,
            converter, altitude, store, mission_id, limit=4
        )

        print("\nPHASE 2: CONTROLLED WITHDRAWAL")

        withdrawal_time = time.monotonic()

        tracker.pause_region(region_id, original)

        store.save(mission_id, tracker)

        print("Withdrawal checkpoint saved")

        await land_drone(
            drones[original], original
        )

        started.remove(original)

        print("\nPHASE 3: REPLACEMENT SELECTION")

        candidates = {}

        for drone_id, drone in drones.items():

            if drone_id == original:
                continue

            try:
                candidates[drone_id] = (
                    await get_candidate(drone, converter)
                )

            except Exception as error:
                print(f"D{drone_id:02d} excluded: {error}")

        region = tracker.regions[region_id]

        target = region["waypoints"][
            region["completed_waypoints"]
        ]

        result = selector.select(
            original, target, candidates
        )

        for item in result["rankings"]:
            print(
                f"D{item['drone_id']:02d} | "
                f"Score: {item['score']:.4f}"
            )

        if result["selected"] is None:
            raise RuntimeError("No eligible replacement")

        replacement = result["selected"]["drone_id"]

        print(f"\nSELECTED REPLACEMENT: D{replacement:02d}")

        tracker.transfer_region(
            region_id, original, replacement
        )

        store.save(mission_id, tracker)

        print("Replacement ownership checkpoint saved")

        print("\nPHASE 4: MISSION RESUMPTION")

        check = await get_candidate(
            drones[replacement], converter
        )

        if (
            check["health"] != "HEALTHY"
            or not check["available"]
            or check["battery"] < 30
        ):
            raise RuntimeError("Replacement not ready")

        started.append(replacement)

        await takeoff(
            drones[replacement], replacement, altitude
        )

        await execute_waypoints(
            drones[replacement], replacement,
            tracker, region_id,
            converter, altitude, store, mission_id
        )

        recovery_duration = (
            time.monotonic() - withdrawal_time
        )

        await land_drone(
            drones[replacement], replacement
        )

        started.remove(replacement)

        assert region["completed_waypoints"] == 10
        assert region["status"] == "COMPLETED"
        assert len(region["history"]) == 10

        report = {
            "experiment": "persistent_physical_recovery",
            "mission_id": mission_id,
            "region": region,
            "replacement_rankings": result["rankings"],
            "recovery_events": tracker.events,
            "withdrawal_to_completion_seconds": recovery_duration,
            "total_duration_seconds": (
                time.monotonic() - start_time
            )
        }

        Path("experiments").mkdir(exist_ok=True)

        filename = (
            f"experiments/physical_recovery_"
            f"{time.time_ns()}.json"
        )

        with open(filename, "w") as f:
            json.dump(report, f, indent=2)

        saved = store.load(mission_id)

        assert saved["regions"][region_id]["status"] == "COMPLETED"
        assert saved["regions"][region_id]["completed_waypoints"] == 10
        assert saved["regions"][region_id]["assigned_drone"] == replacement

        print("FINAL DATABASE CHECKPOINT VERIFIED")
        print("\nFINAL RECOVERY SUMMARY")
        print(f"Original drone: D{original:02d}")
        print(f"Replacement drone: D{replacement:02d}")
        print("Completed waypoints: 10/10")
        print("Mission completion: 100%")
        print(f"Recovery events: {len(tracker.events)}")
        print(f"Recovery duration: {recovery_duration:.2f}s")
        print(f"Report: {filename}")
        print("\nPHYSICAL MISSION RECOVERY PASSED")

    finally:

        for drone_id in started:

            try:
                await asyncio.wait_for(
                    drones[drone_id].action.land(), 15
                )

                await asyncio.wait_for(
                    wait_grounded(drones[drone_id]), 300
                )

                print(f"D{drone_id:02d} fallback landing confirmed")

            except Exception as error:
                print(
                    f"D{drone_id:02d} LANDING UNCONFIRMED: "
                    f"{error}"
                )


async def wait_grounded(drone):

    async for in_air in drone.telemetry.in_air():
        if not in_air:
            break

    async for armed in drone.telemetry.armed():
        if not armed:
            return


if __name__ == "__main__":
    asyncio.run(main())
