import asyncio
import json
import time

from mavsdk import System

from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mission.navigation_controller import NavigationController
from backend.app.mission.mission_coordinator import MissionCoordinator


async def connect_drone(drone_id):

    drone = System(port=50050 + drone_id)

    await drone.connect(
        system_address=f"udpin://0.0.0.0:{14539 + drone_id}"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            break

    async for health in drone.telemetry.health():
        if (
            health.is_global_position_ok
            and health.is_home_position_ok
            and health.is_armable
        ):
            break

    async for armed in drone.telemetry.armed():
        if armed:
            raise RuntimeError(f"D{drone_id:02d} already armed")
        break

    async for in_air in drone.telemetry.in_air():
        if in_air:
            raise RuntimeError(f"D{drone_id:02d} already airborne")
        break

    print(f"D{drone_id:02d} READY")

    return drone


async def takeoff(drone, drone_id, altitude):

    await drone.action.set_takeoff_altitude(altitude)
    await drone.action.arm()
    await drone.action.takeoff()

    async def wait():
        async for position in drone.telemetry.position():
            if position.relative_altitude_m >= altitude - 0.5:
                return

    await asyncio.wait_for(wait(), timeout=180)

    print(f"D{drone_id:02d} TAKEOFF COMPLETED")


async def execute_mission(
    drone, drone_id, coordinator, converter
):

    mission = coordinator.missions[drone_id]

    async for home in drone.telemetry.home():
        home_altitude = home.absolute_altitude_m
        break

    controller = NavigationController(
        drone,
        converter,
        home_altitude
    )

    mission["status"] = "IN_PROGRESS"

    for i, waypoint in enumerate(mission["waypoints"], 1):

        print(
            f"\nD{drone_id:02d} | "
            f"{mission['region_id']} | "
            f"Waypoint {i}/10"
        )

        await controller.goto_waypoint(
            waypoint["north"],
            waypoint["east"],
            waypoint["altitude"]
        )

        coordinator.update_progress(drone_id)

        completed = sum(
            coordinator.missions[d]["completed_waypoints"]
            for d in [1, 2]
        )

        print(
            f"\nD{drone_id:02d} completed waypoint {i}"
            f"\nCombined progress: {completed}/20"
            f" ({completed/20*100:.1f}%)"
        )

    print(f"\nD{drone_id:02d} REGION MISSION COMPLETED")


async def land_drone(drone, drone_id):

    print(f"D{drone_id:02d} RETURNING HOME")

    await drone.action.return_to_launch()

    async def wait():
        async for in_air in drone.telemetry.in_air():
            if not in_air:
                break

        async for armed in drone.telemetry.armed():
            if not armed:
                return

    await asyncio.wait_for(wait(), timeout=300)

    print(f"D{drone_id:02d} LANDED AND DISARMED")


async def main():

    coordinator = MissionCoordinator()
    coordinator.generate_missions()

    with open("simulation/configs/mission_origin.json") as file:
        origin = json.load(file)

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    drones = {}
    started = []

    for drone_id in [1, 2]:
        drones[drone_id] = await asyncio.wait_for(
            connect_drone(drone_id),
            timeout=90
        )

    start = time.monotonic()

    try:

        print("\nSTARTING COORDINATED TAKEOFF")

        for drone_id in [2, 1]:

            started.append(drone_id)

            await takeoff(
                drones[drone_id],
                drone_id,
                coordinator.missions[drone_id]["altitude"]
            )

        print("\nSTARTING SIMULTANEOUS MISSIONS")

        async with asyncio.TaskGroup() as group:

            for drone_id in [1, 2]:

                group.create_task(
                    execute_mission(
                        drones[drone_id],
                        drone_id,
                        coordinator,
                        converter
                    )
                )

        print("\nALL 20 WAYPOINTS COMPLETED")

        for drone_id in [1, 2]:

            await land_drone(
                drones[drone_id],
                drone_id
            )

            started.remove(drone_id)

        print("\nTWO-DRONE MISSION COMPLETED")

        print(
            f"Total mission time: "
            f"{time.monotonic() - start:.2f} seconds"
        )

    finally:

        for drone_id in started:

            try:
                await asyncio.wait_for(
                    drones[drone_id].action.land(),
                    timeout=10
                )
                print(f"D{drone_id:02d} fallback landing requested")

            except Exception as error:
                print(f"D{drone_id:02d} landing error: {error}")


if __name__ == "__main__":
    asyncio.run(main())
