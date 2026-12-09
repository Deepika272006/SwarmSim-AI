import asyncio
import time

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)


async def main():

    manager = TelemetryManager(10)
    task = asyncio.create_task(manager.start())

    print("="*60)
    print("SWARMSIM AI - STATE FRESHNESS DIAGNOSTIC")
    print("="*60)

    try:

        deadline = time.monotonic() + 180

        print("Waiting for all drone states...")

        while True:

            ready = all(
                a.connected
                and a.last_armed_update > 0
                and a.last_in_air_update > 0
                and a.heartbeat_age() <= 2
                for a in manager.agents.values()
            )

            if ready:
                break

            if time.monotonic() > deadline:
                raise RuntimeError(
                    "State initialization timeout"
                )

            await asyncio.sleep(0.5)

        print("All ten drone states initialized")

        max_armed_age = 0.0
        max_air_age = 0.0
        stale_samples = 0

        for cycle in range(1, 31):

            now = time.monotonic()

            print(f"\nCYCLE {cycle:02d}/30")

            for drone_id, agent in manager.agents.items():

                assert agent.connected
                assert agent.last_armed_update > 0
                assert agent.last_in_air_update > 0

                armed_age = now - agent.last_armed_update
                air_age = now - agent.last_in_air_update

                max_armed_age = max(
                    max_armed_age, armed_age
                )

                max_air_age = max(
                    max_air_age, air_age
                )

                fresh = (
                    0 <= armed_age <= 2
                    and 0 <= air_age <= 2
                )

                if not fresh:
                    stale_samples += 1

                print(
                    f"D{drone_id:02d} | "
                    f"Armed: {agent.armed} | "
                    f"In air: {agent.in_air} | "
                    f"Armed age: {armed_age:.2f}s | "
                    f"Air age: {air_age:.2f}s | "
                    f"{'FRESH' if fresh else 'STALE'}"
                )

                if agent.armed or agent.in_air:
                    raise RuntimeError(
                        "Unexpected drone activation"
                    )

            await asyncio.sleep(1)

        print("\nFINAL RESULTS")
        print("Drone samples:", 300)
        print("Maximum armed age:", max_armed_age)
        print("Maximum in-air age:", max_air_age)
        print("Stale samples:", stale_samples)

        if stale_samples == 0:
            print("STATUS: STATE_FRESHNESS_VERIFIED")
        else:
            print("STATUS: STATE_REFRESH_REQUIRES_WORK")

        print("NO FLIGHT COMMANDS EXECUTED")

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
