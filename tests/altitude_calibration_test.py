import asyncio
import json
import math
import statistics
import time

from pathlib import Path
from backend.app.telemetry.telemetry_manager import TelemetryManager


async def main():

    manager = TelemetryManager(10)

    task = asyncio.create_task(manager.start())

    samples = {
        i: [] for i in range(1, 11)
    }

    try:

        print("Waiting for fresh telemetry...")

        deadline = time.monotonic() + 120

        while True:

            if task.done():
                await task

            ready = all(
                agent.connected
                and agent.heartbeat_age() <= 2.0
                and agent.last_velocity_update > 0
                and time.monotonic()
                - agent.last_velocity_update <= 2.0
                for agent in manager.agents.values()
            )

            if ready:
                break

            if time.monotonic() > deadline:
                raise RuntimeError("Telemetry readiness timeout")

            await asyncio.sleep(0.5)

        print("All ten drones connected")
        print("Collecting altitude samples...")

        for i in range(20):

            for drone_id, agent in manager.agents.items():

                if agent.armed or agent.in_air:
                    raise RuntimeError(
                        "All drones must remain grounded and disarmed"
                    )

                if not agent.connected or agent.heartbeat_age() > 2.0:
                    raise RuntimeError("Stale position telemetry")

                if not math.isfinite(agent.absolute_altitude):
                    raise RuntimeError("Invalid altitude")

                samples[drone_id].append(
                    agent.absolute_altitude
                )

            print(f"Sample {i+1}/20")

            await asyncio.sleep(1)

        averages = {
            drone_id: statistics.mean(values)
            for drone_id, values in samples.items()
        }

        reference = statistics.median(
            averages.values()
        )

        print("\nCOMMON ALTITUDE CALIBRATION")
        print(f"Reference altitude: {reference:.3f} m")

        print("\nDrone | Absolute altitude | Ground offset")

        for drone_id, altitude in averages.items():

            offset = altitude - reference

            print(
                f"D{drone_id:02d}   | "
                f"{altitude:.3f} m | "
                f"{offset:+.3f} m"
            )

        spread = max(averages.values()) - min(averages.values())

        print(f"\nAltitude spread: {spread:.3f} m")

        if spread > 1.0:
            raise RuntimeError(
                "Altitude spread exceeds calibration tolerance"
            )

        config = {
            "reference_altitude_m": reference,
            "drone_ground_altitudes": averages,
            "altitude_spread_m": spread,
            "sample_count_per_drone": 20
        }

        path = Path(
            "simulation/configs/altitude_reference.json"
        )

        path.write_text(
            json.dumps(config, indent=4)
        )

        print(f"\nSaved: {path}")
        print("ALTITUDE CALIBRATION COMPLETED")

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
