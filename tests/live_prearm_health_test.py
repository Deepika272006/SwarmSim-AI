import asyncio
import time
import math
import json

from pathlib import Path

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)

FIELDS = (
    "is_gyrometer_calibration_ok",
    "is_accelerometer_calibration_ok",
    "is_magnetometer_calibration_ok",
    "is_local_position_ok",
    "is_global_position_ok",
    "is_home_position_ok",
    "is_armable"
)


async def main():

    manager = TelemetryManager(10)
    task = asyncio.create_task(manager.start())

    results = {}

    def grounded_ready(agent):

        now = time.monotonic()

        samples = (
            agent.last_heartbeat,
            agent.last_velocity_update,
            agent.last_armed_update,
            agent.last_in_air_update
        )

        speed = math.sqrt(
            agent.velocity_north**2
            + agent.velocity_east**2
            + agent.velocity_down**2
        )

        return (
            agent.connected
            and not agent.armed
            and not agent.in_air
            and math.isfinite(speed)
            and speed <= 0.3
            and all(
                0 <= now - sample <= 2.0
                and sample > 0
                for sample in samples
            )
        )

    async def check_health(drone_id):

        drone = manager.drones[drone_id]
        stream = drone.telemetry.health()

        try:

            health = await asyncio.wait_for(
                anext(stream),
                timeout=5
            )

            checks = {
                field: getattr(health, field, False) is True
                for field in FIELDS
            }

            return checks

        finally:

            await stream.aclose()

    try:

        print("WAITING FOR TEN GROUNDED DRONES")

        deadline = time.monotonic() + 180

        while True:

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            if (
                set(manager.agents) == set(range(1, 11))
                and set(manager.drones) == set(range(1, 11))
                and all(
                    grounded_ready(agent)
                    for agent in manager.agents.values()
                )
            ):
                break

            if time.monotonic() >= deadline:
                raise TimeoutError("Grounded readiness timeout")

            await asyncio.sleep(0.25)

        print("ALL TEN DRONES READY")

        for cycle in range(1, 6):

            snapshots = await asyncio.gather(
                *[
                    check_health(i)
                    for i in range(1, 11)
                ]
            )

            if task.done():
                raise RuntimeError("Telemetry manager stopped")

            print(f"\nHEALTH CYCLE {cycle}/5")

            for drone_id, checks in enumerate(snapshots, 1):

                grounded = grounded_ready(
                    manager.agents[drone_id]
                )

                passed = all(checks.values()) and grounded

                results[f"{cycle}-{drone_id}"] = {
                    "drone_id": drone_id,
                    "health": checks,
                    "grounded_ready": grounded,
                    "passed": passed
                }

                print(
                    f"D{drone_id:02d} | "
                    f"Health: {sum(checks.values())}/7 | "
                    f"Grounded: {grounded} | "
                    f"{'PASS' if passed else 'FAIL'}"
                )

                if not passed:
                    print("Failed checks:", [
                        key for key, value in checks.items()
                        if not value
                    ])

            await asyncio.sleep(1)

        passed = sum(
            result["passed"]
            for result in results.values()
        )

        print(f"\nHEALTH VALIDATION: {passed}/50")

        if passed != 50:
            raise RuntimeError("Live health validation failed")

        print("LIVE PRE-ARM HEALTH VALIDATION PASSED")

    finally:

        Path("data/live_prearm_health_report.json").write_text(
            json.dumps(results, indent=2)
        )

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        await manager.shutdown()

        print("NO FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    asyncio.run(main())
