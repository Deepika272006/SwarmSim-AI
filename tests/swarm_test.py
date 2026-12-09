import asyncio
from mavsdk import System

async def connect_drone(drone_id, udp_port, grpc_port):
    drone = System(port=grpc_port)

    print(f"Connecting to Drone {drone_id:02d}...")

    await drone.connect(
        system_address=f"udpin://0.0.0.0:{udp_port}"
    )

    async for state in drone.core.connection_state():
        if state.is_connected:
            print(f"SUCCESS: Drone {drone_id:02d} connected!")
            break

    async for position in drone.telemetry.position():
        print(f"Drone {drone_id:02d} GPS:")
        print(f"Latitude: {position.latitude_deg}")
        print(f"Longitude: {position.longitude_deg}")
        print(f"Altitude: {position.relative_altitude_m}")
        break

    return drone

async def main():
    drones = await asyncio.gather(
        connect_drone(1, 14540, 50051),
        connect_drone(2, 14541, 50052)
    )

    print("\nBoth drones connected successfully!")
    print(f"Active swarm size: {len(drones)}")

asyncio.run(main())
