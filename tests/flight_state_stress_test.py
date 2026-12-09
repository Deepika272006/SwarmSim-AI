import asyncio
import time
import json
from pathlib import Path

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)


async def main():

    manager = TelemetryManager(10)
    task = asyncio.create_task(manager.start())

    fields = {
        "position": "last_heartbeat",
        "velocity": "last_velocity_update",
        "armed": "last_armed_update",
        "in_air": "last_in_air_update"
    }

    results = {
        i: {
            name: {
                "maximum_age_s": 0.0,
                "stale_samples": 0
            }
            for name in fields
        }
        for i in range(1, 11)
    }

    try:

        print("Waiting for all ten drones...")

        deadline = time.monotonic() + 180

        while True:

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            ready = (
                len(manager.agents) == 10
                and all(
                    a.connected
                    and all(
                        0 <= time.monotonic() - getattr(a, field) <= 2
                        for field in fields.values()
                    )
                    for a in manager.agents.values()
                )
            )

            if ready:
                break

            if time.monotonic() > deadline:
                raise TimeoutError("Connection timeout")

            await asyncio.sleep(0.25)

        print("ALL TEN DRONES CONNECTED")
        print("FLIGHT COMMANDS DISABLED")

        for cycle in range(1, 241):

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            now = time.monotonic()

            for drone_id, agent in manager.agents.items():

                if not agent.connected:
                    raise RuntimeError(
                        f"D{drone_id:02d} disconnected"
                    )

                if agent.armed or agent.in_air:
                    raise RuntimeError(
                        f"D{drone_id:02d} not safely grounded"
                    )

                for name, field in fields.items():

                    age = now - getattr(agent, field)

                    entry = results[drone_id][name]

                    entry["maximum_age_s"] = max(
                        entry["maximum_age_s"], age
                    )

                    if not 0 <= age <= 2:

                        entry["stale_samples"] += 1

            if cycle % 20 == 0:

                print(f"\nCycle {cycle}/240")

                for name in fields:

                    worst = max(
                        results[i][name]["maximum_age_s"]
                        for i in results
                    )

                    print(
                        f"{name:10s}: "
                        f"maximum age = {worst:.3f}s"
                    )

            await asyncio.sleep(0.25)

        print("\n===== FINAL RESULTS =====")

        total_stale = 0

        for drone_id, streams in results.items():

            print(f"\nD{drone_id:02d}")

            for name, entry in streams.items():

                total_stale += entry["stale_samples"]

                print(
                    f"{name:10s} | "
                    f"Max age: {entry['maximum_age_s']:.3f}s | "
                    f"Stale: {entry['stale_samples']}"
                )

        report = {
            "cycles": 240,
            "drones": 10,
            "total_samples": 9600,
            "total_stale_samples": total_stale,
            "results": results,
            "status": (
                "PASSED" if total_stale == 0 else "FAILED"
            )
        }

        Path("data/flight_state_stress_report.json").write_text(
            json.dumps(report, indent=2, allow_nan=False)
        )

        print("\nTOTAL SAMPLES: 9600")
        print("STALE SAMPLES:", total_stale)
        print("FINAL STATUS:", report["status"])

        if total_stale:
            raise RuntimeError("Telemetry stress test failed")

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        await manager.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
