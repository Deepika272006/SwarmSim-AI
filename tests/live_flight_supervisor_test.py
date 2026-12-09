import asyncio
import json
import time

from pathlib import Path

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.mission.flight_supervisor import (
    FlightSupervisor
)


async def main():

    origin = json.loads(
        Path(
            "simulation/configs/mission_origin.json"
        ).read_text()
    )

    reference = json.loads(
        Path(
            "simulation/configs/altitude_reference.json"
        ).read_text()
    )["reference_altitude_m"]

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = TelemetryManager(10)

    supervisor = FlightSupervisor(
        converter,
        reference
    )

    task = asyncio.create_task(manager.start())

    records = []

    print("=" * 60)
    print("SWARMSIM AI - INTEGRATED LIVE FLIGHT SUPERVISOR")
    print("=" * 60)

    def ready():

        now = time.monotonic()

        return (
            len(manager.agents) == 10
            and all(
                a.connected
                and 0 <= a.heartbeat_age() <= 2
                and 0 <= now - a.last_velocity_update <= 2
                and 0 <= now - a.last_armed_update <= 2
                and 0 <= now - a.last_in_air_update <= 2
                and not a.armed
                and not a.in_air
                for a in manager.agents.values()
            )
        )

    try:

        deadline = time.monotonic() + 180

        print("Waiting for complete fresh telemetry...")

        while not ready():

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            if time.monotonic() > deadline:
                raise RuntimeError("Preflight timeout")

            await asyncio.sleep(0.25)

        print("All ten drones ready")
        print("Starting integrated monitoring...\n")

        for cycle in range(1, 241):

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            result = supervisor.evaluate(
                manager.agents,
                active_drone=4
            )

            passed = (
                result["approved"]
                and result["validated_pairs"] == 45
                and result["predicted_pairs"] == 45
            )

            record = {
                "cycle": cycle,
                "passed": passed,
                **result
            }

            records.append(record)

            if not passed:

                print("SAFETY VALIDATION FAILED")
                print(result["abort_reasons"])

                break

            if cycle == 1 or cycle % 4 == 0:

                current = result["minimum_separation_m"]

                predicted = result[
                    "minimum_predicted_separation_m"
                ]

                print(
                    f"Cycle {cycle:03d}/240 | "
                    f"Current: {current:.3f} m | "
                    f"Predicted: {predicted:.3f} m | "
                    "SAFE"
                )

            await asyncio.sleep(0.25)

    finally:

        passed_cycles = sum(
            r["passed"] for r in records
        )

        approved = (
            len(records) == 240
            and passed_cycles == 240
            and not supervisor.aborted
        )

        report = {
            "total_cycles": len(records),
            "passed_cycles": passed_cycles,
            "minimum_current_separation_m": (
                supervisor.minimum_observed
                if records else None
            ),
            "minimum_predicted_separation_m": (
                supervisor.minimum_predicted
                if any(r["predictions"] for r in records)
                else None
            ),
            "abort_latched": supervisor.aborted,
            "abort_reasons": supervisor.abort_reasons,
            "status": (
                "INTEGRATED_SUPERVISOR_VERIFIED"
                if approved
                else "VALIDATION_FAILED"
            ),
            "records": records
        }

        import math

        for key in [
            "minimum_current_separation_m",
            "minimum_predicted_separation_m"
        ]:
            value = report[key]

            if value is not None and not math.isfinite(value):
                report[key] = None

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        Path("data").mkdir(exist_ok=True)

        Path(
            "data/integrated_supervisor_report.json"
        ).write_text(
            json.dumps(report, indent=2)
        )

        print("\nFINAL RESULTS")
        print("Completed cycles:", len(records))
        print("Passed cycles:", passed_cycles)

        print(
            "Minimum current separation:",
            report["minimum_current_separation_m"]
        )

        print(
            "Minimum predicted separation:",
            report["minimum_predicted_separation_m"]
        )

        print("Abort latched:", supervisor.aborted)
        print("STATUS:", report["status"])
        print("NO FLIGHT COMMANDS EXECUTED")

    assert approved, "Integrated safety validation failed"


if __name__ == "__main__":
    asyncio.run(main())
