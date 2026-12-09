import asyncio
from mavsdk import System

async def connect_drone(i):
    udp_port = 14540 + i
    grpc_port = 50051 + i

    drone = System(port=grpc_port)

    await drone.connect(
        system_address=f"udpin://0.0.0.0:{udp_port}"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            print(f"Drone {i+1:02d} CONNECTED")
            break

    async for health in drone.telemetry.health():
        if health.is_global_position_ok and health.is_home_position_ok and health.is_armable:
            print(f"Drone {i+1:02d} READY")
            break

    return drone

async def main():
    drones = await asyncio.wait_for(
        asyncio.gather(
            *(connect_drone(i) for i in range(5))
        ),
        timeout=120
    )

    print("\nALL FIVE DRONES READY!")
    print(f"Active swarm size: {len(drones)}")

asyncio.run(main())
