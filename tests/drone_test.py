
import asyncio
from mavsdk import System

async def main():
    drone = System()
    print("Connecting to SwarmSim Drone 01...")

    await drone.connect(system_address="udpin://0.0.0.0:14540")

    async for state in drone.core.connection_state():
        if state.is_connected:
            print("SUCCESS: Drone 01 connected!")
            break

    async for position in drone.telemetry.position():
        print("Latitude:", position.latitude_deg)
        print("Longitude:", position.longitude_deg)
        print("Altitude:", position.relative_altitude_m)
        break

asyncio.run(main())
