import asyncio
from mavsdk import System

NUM_DRONES = 10
ALTITUDE = 5.0

async def connect_drone(i):
    drone = System(port=50051 + i)

    await drone.connect(
        system_address=f"udpin://0.0.0.0:{14540+i}"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            print(f"D{i+1:02d} CONNECTED")
            break

    async for health in drone.telemetry.health():
        if (
            health.is_global_position_ok
            and health.is_home_position_ok
            and health.is_armable
        ):
            print(f"D{i+1:02d} READY")
            break

    await drone.action.set_takeoff_altitude(ALTITUDE)

    return drone

async def reach_altitude(drone, i):
    async for position in drone.telemetry.position():
        if position.relative_altitude_m >= 4.5:
            print(f"D{i+1:02d} ALTITUDE REACHED")
            return

async def wait_for_landing(drone, i):
    async for in_air in drone.telemetry.in_air():
        if not in_air:
            print(f"D{i+1:02d} LANDED")
            return

async def execute_all(commands):
    results = await asyncio.gather(
        *commands, return_exceptions=True
    )

    for result in results:
        if isinstance(result, Exception):
            raise result

async def main():
    drones = await asyncio.wait_for(
        asyncio.gather(
            *(connect_drone(i) for i in range(NUM_DRONES))
        ),
        timeout=240
    )

    try:
        print("\nARMING ALL DRONES")

        await execute_all(
            [d.action.arm() for d in drones]
        )

        print("\nSWARM TAKEOFF")

        await execute_all(
            [d.action.takeoff() for d in drones]
        )

        await asyncio.wait_for(
            asyncio.gather(
                *(reach_altitude(d, i)
                  for i, d in enumerate(drones))
            ),
            timeout=180
        )

        print("\nALL DRONES HOVERING")

        await asyncio.sleep(20)

    finally:
        print("\nLANDING ALL DRONES")

        results = await asyncio.gather(
            *(d.action.land() for d in drones),
            return_exceptions=True
        )

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"D{i+1:02d} landing error: {result}")

        await asyncio.wait_for(
            asyncio.gather(
                *(wait_for_landing(d, i)
                  for i, d in enumerate(drones))
            ),
            timeout=240
        )

    print("\nSWARM MISSION COMPLETED")

asyncio.run(main())
