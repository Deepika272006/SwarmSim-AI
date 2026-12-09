import asyncio
from mavsdk import System

from backend.app.mission.coordinate_converter import CoordinateConverter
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
        if health.is_global_position_ok:
            break

    async for position in drone.telemetry.position():

        latitude = position.latitude_deg
        longitude = position.longitude_deg

        print("\nCOMMON GPS ORIGIN")
        print("Latitude:", latitude)
        print("Longitude:", longitude)

        converter = CoordinateConverter(
            latitude, longitude
        )

        planner = MissionPlanner()
        planner.generate_regions()

        print("\nREGION GPS COORDINATES")

        for region_id, region in planner.regions.items():

            lat, lon = converter.local_to_global(
                region.north,
                region.east
            )

            print(
                f"{region_id}: "
                f"Lat={lat:.8f}, "
                f"Lon={lon:.8f}"
            )

        print("\nCOORDINATE CONVERSION SUCCESSFUL")

        break


if __name__ == "__main__":
    asyncio.run(main())
