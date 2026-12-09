import asyncio
from mavsdk import System

async def main():
    drone = System()

    print("Connecting to Drone 01...")
    await drone.connect(
        system_address="udpin://0.0.0.0:14540"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            print("Drone connected!")
            break

    print("Waiting for GPS and position...")

    async for health in drone.telemetry.health():
        if health.is_global_position_ok and health.is_home_position_ok:
            print("Drone ready!")
            break

    await drone.action.set_takeoff_altitude(5.0)

    print("Arming drone...")
    await drone.action.arm()

    print("Taking off...")
    await drone.action.takeoff()

    await asyncio.sleep(10)

    print("Hovering...")
    await asyncio.sleep(5)

    print("Landing...")
    await drone.action.land()

    async for in_air in drone.telemetry.in_air():
        if not in_air:
            print("Mission completed successfully!")
            break

asyncio.run(main())
