import asyncio
import json
import math
import time
from pathlib import Path

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)

DURATION = 600
INTERVAL = 0.1
LIMIT = 2.0

FIELDS = {
    "position": "last_heartbeat",
    "velocity": "last_velocity_update",
    "armed": "last_armed_update",
    "in_air": "last_in_air_update"
}


def get_ages(agent):

    now = time.monotonic()

    return {
        name: (
            now - getattr(agent, attr)
            if getattr(agent, attr) > 0
            else float("inf")
        )
        for name, attr in FIELDS.items()
    }


async def main():

    manager = TelemetryManager(10)

    task = asyncio.create_task(manager.start())

    stats = {
        i: {
            "samples": 0,
            "unavailable": 0,
            "disconnected": 0,
            "max_age": {
                name: 0.0 for name in FIELDS
            },
            "stale_samples": {
                name: 0 for name in FIELDS
            },
            "missing_samples": {
                name: 0 for name in FIELDS
            }
        }
        for i in range(1, 11)
    }

    completed = False
    started = None

    try:

        print("WAITING FOR ALL TELEMETRY STREAMS")

        deadline = time.monotonic() + 180

        while True:

            if task.done():
                await task
                raise RuntimeError(
                    "Telemetry manager stopped"
                )

            ready = all(
                a.connected
                and all(
                    getattr(a, attr) > 0
                    for attr in FIELDS.values()
                )
                for a in manager.agents.values()
            )

            if ready:
                break

            if time.monotonic() > deadline:
                raise RuntimeError(
                    "Telemetry initialization timeout"
                )

            await asyncio.sleep(0.2)

        for i, agent in manager.agents.items():

            if agent.armed or agent.in_air:
                raise RuntimeError(
                    f"D{i:02d} is not grounded/disarmed"
                )

            if max(get_ages(agent).values()) > LIMIT:
                raise RuntimeError(
                    f"D{i:02d} initial state is stale"
                )

        print("ALL TEN DRONES GROUNDED AND DISARMED")
        print("STARTING 600-SECOND DIAGNOSTIC")

        started = time.monotonic()
        next_print = 0

        while time.monotonic() - started < DURATION:

            if task.done():
                await task
                raise RuntimeError(
                    "Telemetry manager stopped"
                )

            unavailable = []

            for i, agent in manager.agents.items():

                if agent.armed or agent.in_air:
                    raise RuntimeError(
                        f"D{i:02d} unexpected flight state"
                    )

                ages = get_ages(agent)
                record = stats[i]

                record["samples"] += 1

                if not agent.connected:
                    record["disconnected"] += 1

                bad = not agent.connected

                for field, age in ages.items():

                    if math.isfinite(age):

                        record["max_age"][field] = max(
                            record["max_age"][field],
                            age
                        )

                    else:

                        record["missing_samples"][field] += 1

                    if age > LIMIT or age < 0:

                        record["stale_samples"][field] += 1
                        bad = True

                if bad:

                    record["unavailable"] += 1
                    unavailable.append(i)

            elapsed = time.monotonic() - started

            if elapsed >= next_print:

                print(
                    f"TIME {elapsed:.1f}/600s | "
                    f"CURRENT UNAVAILABLE: {unavailable} | "
                    f"TOTAL BAD SAMPLES: "
                    f"{sum(r['unavailable'] for r in stats.values())}",
                    flush=True
                )

                next_print += 30

            await asyncio.sleep(INTERVAL)

        completed = True

    finally:

        print("\n===== TELEMETRY RESULTS =====")

        for i, record in stats.items():

            samples = record["samples"]

            availability = (
                100 * (
                    1 - record["unavailable"] / samples
                )
                if samples else 0
            )

            record["availability_percent"] = availability

            print(
                f"D{i:02d} | "
                f"Availability: {availability:.3f}% | "
                f"Unavailable: {record['unavailable']} | "
                f"Disconnected: {record['disconnected']}"
            )

            for field in FIELDS:

                print(
                    f"  {field:10} | "
                    f"Max finite age: "
                    f"{record['max_age'][field]:.3f}s | "
                    f"Stale: "
                    f"{record['stale_samples'][field]} | "
                    f"Missing: "
                    f"{record['missing_samples'][field]}"
                )

        passed = completed and all(
            r["samples"] > 0
            and r["unavailable"] == 0
            for r in stats.values()
        )

        report = {
            "completed": completed,
            "passed": passed,
            "duration_s": (
                time.monotonic() - started
                if started is not None else 0
            ),
            "threshold_s": LIMIT,
            "drones": stats
        }

        path = Path(
            "results/benchmarks/grounded_telemetry.json"
        )

        path.parent.mkdir(
            parents=True, exist_ok=True
        )

        path.write_text(
            json.dumps(report, indent=2)
        )

        print(
            "\nTELEMETRY BENCHMARK:",
            "PASS" if passed else "FAIL"
        )

        print("REPORT SAVED:", path)

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        await manager.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
