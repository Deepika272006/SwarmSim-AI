import asyncio
from mavsdk import System

async def connect_drone(drone_id, udp_port, grpc_port):
    drone = System(port=grpc_port)

    await drone.connect(
        system_address=f"udpin://0.0.0.0:{udp_port}"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            print(f"Drone {drone_id} connected")
            break

    async for health in drone.telemetry.health():
        if health.is_global_position_ok and health.is_home_position_ok and health.is_armable:
            print(f"Drone {drone_id} ready")
            break

    await drone.action.set_takeoff_altitude(5.0)

    return drone

async def main():
    drones = await asyncio.wait_for(
        asyncio.gather(
            connect_drone(1, 14540, 50051),
            connect_drone(2, 14541, 50052)
        ),
        timeout=120
    )

    try:
        print("Arming both drones...")
        results = await asyncio.gather(
            *(d.action.arm() for d in drones),
            return_exceptions=True
        )

        for result in results:
            if isinstance(result, Exception):
                raise result

        print("Swarm taking off...")
        results = await asyncio.gather(
            *(d.action.takeoff() for d in drones),
            return_exceptions=True
        )

        for result in results:
            if isinstance(result, Exception):
                raise result

        await asyncio.sleep(10)

        print("Swarm hovering...")
        await asyncio.sleep(5)

    finally:
        print("Landing both drones...")
        results = await asyncio.gather(
            *(d.action.land() for d in drones),
            return_exceptions=True
        )

        print("Landing command results:", results)

    async def wait_for_landing(drone):
        async for in_air in drone.telemetry.in_air():
            if not in_air:
                return

    await asyncio.wait_for(
        asyncio.gather(
            *(wait_for_landing(d) for d in drones)
        ),
        timeout=90
    )

    print("SWARM MISSION COMPLETED!")

asyncio.run(main())
