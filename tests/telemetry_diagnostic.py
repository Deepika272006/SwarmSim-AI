import asyncio
import time

from backend.app.telemetry.telemetry_manager import TelemetryManager


async def main():

    manager = TelemetryManager(10)

    task = asyncio.create_task(manager.start())

    stats = {
        i: {
            "samples": 0,
            "stale": 0,
            "disconnected": 0,
            "max_position_age": 0.0,
            "max_velocity_age": 0.0
        }
        for i in range(1, 11)
    }

    try:

        print("Waiting for telemetry...")

        deadline = time.monotonic() + 120

        while not all(
            agent.connected
            and agent.last_heartbeat > 0
            and agent.last_velocity_update > 0
            for agent in manager.agents.values()
        ):

            if task.done():
                await task

            if time.monotonic() > deadline:
                raise RuntimeError("Connection timeout")

            await asyncio.sleep(0.5)

        print("All ten drones connected")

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

        print("All drones grounded and disarmed")
        print("Starting 60-second diagnostic\n")

        for cycle in range(60):

            if task.done():
                await task

            unavailable = []

            for drone_id, agent in manager.agents.items():

                position_age = agent.heartbeat_age()

                velocity_age = (
                    time.monotonic()
                    - agent.last_velocity_update
                )

                data = stats[drone_id]

                data["samples"] += 1

                data["max_position_age"] = max(
                    data["max_position_age"],
                    position_age
                )

                data["max_velocity_age"] = max(
                    data["max_velocity_age"],
                    velocity_age
                )

                if not agent.connected:
                    data["disconnected"] += 1

                if (
                    not agent.connected
                    or position_age > 2.0
                    or velocity_age > 2.0
                ):

                    data["stale"] += 1

                    unavailable.append(
                        f"D{drone_id:02d}"
                        f"(P={position_age:.2f}s,"
                        f"V={velocity_age:.2f}s,"
                        f"C={agent.connected})"
                    )

            print(
                f"Cycle {cycle+1:02d}/60 | "
                f"Unavailable: "
                f"{', '.join(unavailable) or 'NONE'}"
            )

            await asyncio.sleep(1)

        print("\nTELEMETRY DIAGNOSTIC SUMMARY")

        for drone_id, data in stats.items():

            availability = (
                1 - data["stale"] / data["samples"]
            ) * 100

            print(
                f"D{drone_id:02d} | "
                f"Availability: {availability:.1f}% | "
                f"Stale: {data['stale']} | "
                f"Disconnected: {data['disconnected']} | "
                f"Max position age: "
                f"{data['max_position_age']:.2f}s | "
                f"Max velocity age: "
                f"{data['max_velocity_age']:.2f}s"
            )

        print("\nDIAGNOSTIC COMPLETED")

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
