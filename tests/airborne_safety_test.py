import asyncio
import json
import math
import time

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.swarm.safety_engine import SafetyEngine


async def wait_until(condition, timeout=180):

    deadline = time.monotonic() + timeout

    while not condition():

        if time.monotonic() > deadline:
            raise RuntimeError("Operation timed out")

        await asyncio.sleep(0.5)


async def main():

    with open("simulation/configs/mission_origin.json") as file:
        origin = json.load(file)

    with open("simulation/configs/altitude_reference.json") as file:
        reference = json.load(file)["reference_altitude_m"]

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = TelemetryManager(10)
    engine = SafetyEngine()

    telemetry_task = asyncio.create_task(manager.start())

    started = []
    minimum = float("inf")
    valid_cycles = 0
    unavailable_cycles = 0
    critical_cycles = 0

    def telemetry_ready():

        return all(
            agent.connected
            and agent.heartbeat_age() <= 2.0
            and agent.last_velocity_update > 0
            and time.monotonic()
            - agent.last_velocity_update <= 2.0
            for agent in manager.agents.values()
        )

    def analyze():

        positions = {}
        ages = {}

        for drone_id, agent in manager.agents.items():

            north, east = converter.global_to_local(
                agent.latitude,
                agent.longitude
            )

            positions[drone_id] = {
                "north": north,
                "east": east,
                "altitude": agent.absolute_altitude - reference,
                "vn": agent.velocity_north,
                "ve": agent.velocity_east,
                "vd": agent.velocity_down
            }

            ages[drone_id] = max(
                agent.heartbeat_age(),
                time.monotonic() - agent.last_velocity_update
                if agent.last_velocity_update > 0
                else float("inf")
            )

        return engine.evaluate(
            positions,
            manager.agents,
            ages
        )

    async def monitor():

        nonlocal minimum
        nonlocal valid_cycles
        nonlocal unavailable_cycles
        nonlocal critical_cycles

        while True:

            result = analyze()

            if result["status"] != "ANALYSIS_COMPLETE":

                unavailable_cycles += 1
                print("SAFETY: TELEMETRY UNAVAILABLE")

                for drone_id, agent in manager.agents.items():

                    position_age = agent.heartbeat_age()

                    velocity_age = (
                        time.monotonic()
                        - agent.last_velocity_update
                        if agent.last_velocity_update > 0
                        else float("inf")
                    )

                    if (
                        not agent.connected
                        or position_age > 2.0
                        or velocity_age > 2.0
                    ):

                        print(
                            f"  D{drone_id:02d} | "
                            f"Connected: {agent.connected} | "
                            f"Position age: {position_age:.2f}s | "
                            f"Velocity age: {velocity_age:.2f}s | "
                            f"Altitude: {agent.altitude:.2f}m"
                        )

            else:

                valid_cycles += 1

                relevant = [
                    p for p in result["predictions"]
                    if manager.agents[p["drone_1"]].in_air
                    or manager.agents[p["drone_2"]].in_air
                ]

                if relevant:

                    current = min(
                        p["current_distance"]
                        for p in relevant
                    )

                    predicted = min(
                        p["predicted_distance"]
                        for p in relevant
                    )

                    minimum = min(minimum, current)

                    critical = sum(
                        p["risk"] == "CRITICAL"
                        for p in relevant
                    )

                    if critical:
                        critical_cycles += 1

                    print(
                        f"Current min: {current:.2f} m | "
                        f"Predicted min: {predicted:.2f} m | "
                        f"Critical pairs: {critical} | "
                        f"Recommendations: "
                        f"{len(result['recommendations'])}"
                    )

            await asyncio.sleep(1)

    monitor_task = None

    try:

        print("Waiting for ten drones...")

        await wait_until(telemetry_ready, 120)

        for drone_id, drone in manager.drones.items():

            armed = await asyncio.wait_for(
                anext(drone.telemetry.armed()), 15
            )

            in_air = await asyncio.wait_for(
                anext(drone.telemetry.in_air()), 15
            )

            if armed or in_air:
                raise RuntimeError(
                    f"D{drone_id:02d} is not grounded and disarmed"
                )

        print("All ten drones grounded and disarmed")

        for drone_id in [1, 2]:

            drone = manager.drones[drone_id]

            async def check_health():

                async for health in drone.telemetry.health():

                    if (
                        health.is_global_position_ok
                        and health.is_home_position_ok
                        and health.is_armable
                    ):
                        return

            await asyncio.wait_for(check_health(), 90)

        monitor_task = asyncio.create_task(monitor())

        for drone_id, altitude in [(2, 16.0), (1, 10.0)]:

            if not telemetry_ready():
                raise RuntimeError("Telemetry unavailable")

            drone = manager.drones[drone_id]

            print(f"\nD{drone_id:02d} TAKEOFF TO {altitude} m")

            await drone.action.set_takeoff_altitude(altitude)

            started.append(drone_id)

            await drone.action.arm()
            await drone.action.takeoff()

            await wait_until(
                lambda: manager.agents[drone_id].altitude
                >= altitude - 0.5
            )

            print(f"D{drone_id:02d} TAKEOFF COMPLETED")

        print("\nBOTH DRONES AIRBORNE")
        print("Monitoring hover for 20 seconds")

        await asyncio.sleep(20)

        for drone_id in [1, 2]:

            print(f"\nD{drone_id:02d} LANDING")

            await manager.drones[drone_id].action.land()

            await wait_until(
                lambda: (
                    manager.agents[drone_id].connected
                    and manager.agents[drone_id].heartbeat_age() <= 2
                    and not manager.agents[drone_id].in_air
                    and not manager.agents[drone_id].armed
                ),
                300
            )

            started.remove(drone_id)

            print(f"D{drone_id:02d} LANDED AND DISARMED")

        print("\nAIRBORNE SAFETY TEST SUMMARY")

        print(f"Valid analysis cycles: {valid_cycles}")
        print(f"Unavailable cycles: {unavailable_cycles}")
        print(f"Critical prediction cycles: {critical_cycles}")

        if math.isfinite(minimum):
            print(f"Minimum observed separation: {minimum:.2f} m")

        print("Automatic avoidance commands: DISABLED")
        print("AIRBORNE MONITORING TEST COMPLETED")

    finally:

        for drone_id in started:

            try:

                await asyncio.wait_for(
                    manager.drones[drone_id].action.land(),
                    15
                )

                print(f"D{drone_id:02d} fallback landing requested")

                await wait_until(
                    lambda: (
                        manager.agents[drone_id].connected
                        and manager.agents[drone_id].heartbeat_age() <= 2
                        and not manager.agents[drone_id].in_air
                        and not manager.agents[drone_id].armed
                    ),
                    300
                )

            except Exception as error:
                print(f"Landing verification error: {error}")

        if monitor_task:
            monitor_task.cancel()
            await asyncio.gather(
                monitor_task,
                return_exceptions=True
            )

        telemetry_task.cancel()

        await asyncio.gather(
            telemetry_task,
            return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
