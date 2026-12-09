import time
import asyncio
from mavsdk import System
from backend.app.agents.drone_agent import DroneAgent


class TelemetryManager:

    def __init__(self, swarm_size=10):
        self.agents = {}
        self.drones = {}

        for i in range(swarm_size):
            drone_id = i + 1

            self.agents[drone_id] = DroneAgent(
                drone_id=drone_id,
                udp_port=14540 + i,
                grpc_port=50051 + i
            )

    async def connect_drone(self, agent):
        drone = System(port=agent.grpc_port)

        self.drones[agent.drone_id] = drone

        await drone.connect(
            system_address=f"udpin://0.0.0.0:{agent.udp_port}"
        )

        self.drones[agent.drone_id] = drone
        async for state in drone.core.connection_state():
            if state.is_connected:
                break

        await drone.telemetry.set_rate_position(2.0)
        await drone.telemetry.set_rate_velocity_ned(2.0)
        await drone.telemetry.set_rate_battery(1.0)
        await drone.telemetry.set_rate_in_air(5.0)

        await asyncio.gather(
            self.monitor_connection(drone, agent),
            self.monitor_position(drone, agent),
            self.monitor_battery(drone, agent),
            self.monitor_velocity(drone, agent),
            self.monitor_armed(drone, agent),
            self.monitor_in_air(drone, agent)
        )

    async def monitor_connection(self, drone, agent):
        async for state in drone.core.connection_state():
            agent.connected = state.is_connected
            if not state.is_connected:
                agent.last_armed_update = 0.0
                agent.last_in_air_update = 0.0

            if state.is_connected:
                agent.status = "ONLINE"
            else:
                agent.status = "DISCONNECTED"

    async def monitor_position(self, drone, agent):
        async for position in drone.telemetry.position():
            agent.latitude = position.latitude_deg
            agent.longitude = position.longitude_deg
            agent.altitude = position.relative_altitude_m
            agent.absolute_altitude = position.absolute_altitude_m
            agent.heartbeat()

    async def monitor_battery(self, drone, agent):
        async for battery in drone.telemetry.battery():
            agent.battery = battery.remaining_percent

    async def monitor_velocity(self, drone, agent):
        async for velocity in drone.telemetry.velocity_ned():
            agent.velocity_north = velocity.north_m_s
            agent.velocity_east = velocity.east_m_s
            agent.velocity_down = velocity.down_m_s
            agent.last_velocity_update = time.monotonic()

    async def monitor_armed(self, drone, agent):
        async for armed in drone.telemetry.armed():
            agent.armed = armed
            agent.last_armed_update = time.monotonic()

    async def monitor_in_air(self, drone, agent):
        async for in_air in drone.telemetry.in_air():
            agent.in_air = in_air
            agent.last_in_air_update = time.monotonic()

    async def start(self):
        await asyncio.gather(
            *[
                self.connect_drone(agent)
                for agent in self.agents.values()
            ]
        )

    async def shutdown(self):

        print("Shutting down telemetry manager...")

        failures = []

        for drone_id, drone in list(self.drones.items()):

            try:

                process = getattr(
                    drone, "_server_process", None
                )

                drone._stop_mavsdk_server()

                if process is not None:

                    await asyncio.to_thread(
                        process.wait, timeout=5
                    )

                print(
                    f"D{drone_id:02d} MAVSDK server stopped"
                )

            except Exception as error:

                failures.append(drone_id)

                print(
                    f"D{drone_id:02d} cleanup error: {error}"
                )

        if failures:
            raise RuntimeError(
                f"Cleanup failed for drones: {failures}"
            )

        self.drones.clear()

        for agent in self.agents.values():

            agent.connected = False
            agent.last_heartbeat = 0.0
            agent.last_velocity_update = 0.0
            agent.last_armed_update = 0.0
            agent.last_in_air_update = 0.0

        print("TELEMETRY CLEANUP COMPLETE")

    def get_swarm_data(self):
        return [
            agent.to_dict()
            for agent in self.agents.values()
        ]
