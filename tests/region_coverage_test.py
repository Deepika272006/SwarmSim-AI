import asyncio
import json

from mavsdk import System

from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mission.navigation_controller import NavigationController
from backend.app.mission.mission_planner import MissionPlanner


async def main():

    drone = System(port=50051)

    await drone.connect(
        system_address="udpin://0.0.0.0:14540"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            print("Drone 01 connected")
            break

    async for health in drone.telemetry.health():
        if (
            health.is_global_position_ok
            and health.is_home_position_ok
            and health.is_armable
        ):
            print("Drone 01 ready")
            break

    async for armed in drone.telemetry.armed():
        if armed:
            raise RuntimeError("Drone is already armed")
        break

    async for in_air in drone.telemetry.in_air():
        if in_air:
            raise RuntimeError("Drone is already airborne")
        break

    async for home in drone.telemetry.home():
        home_altitude = home.absolute_altitude_m
        break

    with open("simulation/configs/mission_origin.json") as file:
        origin = json.load(file)

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    controller = NavigationController(
        drone,
        converter,
        home_altitude
    )

    planner = MissionPlanner()
    planner.generate_regions()

    waypoints = planner.generate_waypoints("REGION_01")

    armed_by_test = False

    try:

        await drone.action.set_takeoff_altitude(10.0)

        print("Arming Drone 01")
        await drone.action.arm()
        armed_by_test = True

        print("Taking off")
        await drone.action.takeoff()

        async def wait_for_takeoff():
            async for position in drone.telemetry.position():
                if position.relative_altitude_m >= 9.5:
                    return

        await asyncio.wait_for(
            wait_for_takeoff(),
            timeout=120
        )

        print("Takeoff successful")

        print("\nSTARTING REGION COVERAGE")

        for i, waypoint in enumerate(waypoints, 1):

            print(f"\nWAYPOINT {i}/{len(waypoints)}")

            await controller.goto_waypoint(
                waypoint["north"],
                waypoint["east"],
                waypoint["altitude"]
            )

            print(f"Waypoint progress: {i/len(waypoints)*100:.1f}%")

        print("\nALL REGION WAYPOINTS COMPLETED")

        print("REGION_01 reached successfully")

        await asyncio.sleep(5)

        print("Returning to launch")
        await drone.action.return_to_launch()

        async def wait_for_landing():
            async for in_air in drone.telemetry.in_air():
                if not in_air:
                    return

        await asyncio.wait_for(
            wait_for_landing(),
            timeout=300
        )

        print("Landing successful")
        print("\nREGION COVERAGE MISSION COMPLETED")

    finally:
        if armed_by_test:
            async for in_air in drone.telemetry.in_air():
                if in_air:
                    print("Requesting fallback landing")
                    await drone.action.land()
                break


if __name__ == "__main__":
    asyncio.run(main())
