import asyncio
import json
import math
import time

from pathlib import Path

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.mission.mission_supervisor import (
    MissionSupervisor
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

    supervisor = MissionSupervisor(
        converter,
        reference
    )

    task = asyncio.create_task(manager.start())

    records = []

    print("="*60)
    print("SWARMSIM AI - LIVE MISSION SUPERVISOR")
    print("="*60)

    try:

        print("\nWaiting for fresh telemetry...")

        deadline = time.monotonic() + 180

        while True:

            ready = all(
                a.connected
                and 0 <= a.heartbeat_age() <= 2
                and a.last_velocity_update > 0
                and 0 <= time.monotonic()
                - a.last_velocity_update <= 2
                for a in manager.agents.values()
            )

            if ready:
                break

            if time.monotonic() > deadline:
                raise RuntimeError(
                    "Telemetry readiness timeout"
                )

            await asyncio.sleep(0.5)

        print("All ten drones connected")

        async def verify_grounded(drone_id, drone):

            armed_stream = drone.telemetry.armed()
            air_stream = drone.telemetry.in_air()

            try:

                armed, airborne = await asyncio.wait_for(
                    asyncio.gather(
                        anext(armed_stream),
                        anext(air_stream)
                    ),
                    timeout=15
                )

                if armed or airborne:
                    raise RuntimeError(
                        f"D{drone_id:02d} is not grounded"
                    )

            finally:

                await armed_stream.aclose()
                await air_stream.aclose()

        await asyncio.gather(
            *[
                verify_grounded(d, drone)
                for d, drone in manager.drones.items()
            ]
        )

        print("All drones reported grounded and disarmed")

        print("\nStarting live safety monitoring...\n")

        for cycle in range(1, 61):

            result = supervisor.evaluate(
                manager.agents,
                active_drone=4
            )

            grounded = all(
                not a.armed and not a.in_air
                for a in manager.agents.values()
            )

            approved = (
                result["approved"]
                and grounded
                and result["validated_pairs"] == 45
            )

            record = {
                "cycle": cycle,
                **result,
                "all_grounded": grounded,
                "cycle_passed": approved
            }

            records.append(record)

            minimum = result["minimum_separation_m"]

            separation = (
                f"{minimum:.3f} m"
                if minimum is not None
                else "UNAVAILABLE"
            )

            print(
                f"Cycle {cycle:02d}/60 | "
                f"Pairs: {result['validated_pairs']} | "
                f"Min separation: {separation} | "
                f"{'SAFE' if approved else 'REJECTED'}"
            )

            if not approved:

                print("Safety rejection:", result["reasons"])

                if not grounded:
                    print("Unexpected drone activation")

                break

            await asyncio.sleep(1)

    finally:

        passed = sum(
            r["cycle_passed"] for r in records
        )

        approved = (
            len(records) == 60
            and passed == 60
            and not supervisor.aborted
        )

        minimum = supervisor.minimum_observed

        report = {
            "total_cycles": len(records),
            "passed_cycles": passed,
            "minimum_separation_m": (
                minimum
                if math.isfinite(minimum)
                else None
            ),
            "abort_latched": supervisor.aborted,
            "records": records,
            "status": (
                "LIVE_SUPERVISOR_VERIFIED"
                if approved else
                "LIVE_SUPERVISOR_FAILED"
            )
        }

        Path(
            "data/live_supervisor_report.json"
        ).write_text(
            json.dumps(report, indent=2, allow_nan=False)
        )

        print("\nFINAL RESULTS")
        print("Completed cycles:", len(records))
        print("Passed cycles:", passed)
        print("Minimum separation:", minimum, "m")
        print("Abort latched:", supervisor.aborted)
        print("STATUS:", report["status"])
        print("NO FLIGHT COMMANDS EXECUTED")

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

    assert approved, "Live supervisor validation failed"


if __name__ == "__main__":
    asyncio.run(main())
