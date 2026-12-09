import asyncio
import json
import math
import time

from pathlib import Path

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mission.autonomous_mission_runner import AutonomousMissionRunner


POSITIONS = {
    1: (8.5, 2.5),
    2: (-0.5, 2.5),
    3: (-6.5, 9.5),
    4: (20.5, 2.5),
    5: (14.5, 9.5),
    6: (20.5, 17.5),
    7: (4.5, 24.5),
    8: (5.5, 11.5),
    9: (-1.5, 17.5),
    10: (11.5, 18.5)
}


async def main():

    origin = json.loads(
        Path("simulation/configs/mission_origin.json").read_text()
    )

    reference = json.loads(
        Path("simulation/configs/altitude_reference.json").read_text()
    )["reference_altitude_m"]

    corridor = json.loads(
        Path("data/d04_corridor_report.json").read_text()
    )

    route = json.loads(
        Path("data/d04_continuous_clearance.json").read_text()
    )

    assert corridor["approved"]
    assert corridor["active_drone"] == 4
    assert corridor["validated_pairs"] == 9
    assert corridor["remaining_map_clearance_m"] >= 1.5
    assert corridor["minimum_conservative_separation_m"] >= 6.0

    assert route["approved"]
    assert route["start"] == [20.5, 2.5]
    assert route["target"] == [21.5, 2.5]

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = TelemetryManager(10)

    task = asyncio.create_task(manager.start())

    print("=" * 60)
    print("SWARMSIM AI - LIVE AUTONOMOUS PREFLIGHT")
    print("=" * 60)

    def ready():

        now = time.monotonic()

        return (
            set(manager.agents) == set(POSITIONS)
            and 4 in manager.drones
            and all(
                a.connected
                and 0 <= a.heartbeat_age() <= 2
                and 0 <= now-a.last_velocity_update <= 2
                and 0 <= now-a.last_armed_update <= 2
                and 0 <= now-a.last_in_air_update <= 2
                and not a.armed
                and not a.in_air
                for a in manager.agents.values()
            )
        )

    try:

        deadline = time.monotonic() + 180

        print("Waiting for ten drones...")

        while not ready():

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            if time.monotonic() > deadline:
                raise TimeoutError("Preflight timeout")

            await asyncio.sleep(0.25)

        print("ALL TEN DRONES READY")

        runner = AutonomousMissionRunner(
            manager,
            converter,
            reference
        )

        records = []

        for cycle in range(1, 41):

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            assert ready(), "Telemetry readiness lost"

            positions = []

            for drone_id, agent in manager.agents.items():

                north, east = converter.global_to_local(
                    agent.latitude,
                    agent.longitude
                )

                expected_n, expected_e = POSITIONS[drone_id]

                error = math.hypot(
                    north-expected_n,
                    east-expected_e
                )

                altitude = (
                    agent.absolute_altitude-reference
                )

                speed = math.sqrt(
                    agent.velocity_north**2
                    + agent.velocity_east**2
                    + agent.velocity_down**2
                )

                approved = (
                    math.isfinite(error)
                    and error <= 0.5
                    and abs(altitude) <= 0.5
                    and speed <= 0.3
                    and not agent.armed
                    and not agent.in_air
                )

                positions.append({
                    "drone_id": drone_id,
                    "north": north,
                    "east": east,
                    "altitude_m": altitude,
                    "formation_error_m": error,
                    "speed_mps": speed,
                    "approved": approved
                })

                if cycle == 1:

                    print(
                        f"D{drone_id:02d} | "
                        f"N:{north:.3f} E:{east:.3f} | "
                        f"Error:{error:.3f} m | "
                        f"{'READY' if approved else 'REJECTED'}"
                    )

            safety = runner.safety_check()

            result = runner.supervisor.last_result

            passed = (
                safety
                and result["validated_pairs"] == 45
                and result["predicted_pairs"] == 45
                and all(p["approved"] for p in positions)
            )

            maximum_error = max(
                p["formation_error_m"] for p in positions
            )

            records.append({
                "cycle": cycle,
                "passed": passed,
                "maximum_formation_error_m": maximum_error,
                "minimum_separation_m":
                    result["minimum_separation_m"],
                "minimum_predicted_separation_m":
                    result["minimum_predicted_separation_m"],
                "positions": positions
            })

            print(
                f"Cycle {cycle:02d}/40 | "
                f"Max error: {maximum_error:.3f} m | "
                f"{'SAFE' if passed else 'FAILED'}"
            )

            if not passed:
                print(result)
                break

            await asyncio.sleep(0.25)

        approved = (
            len(records) == 40
            and all(r["passed"] for r in records)
            and not runner.supervisor.aborted
        )

        report = {
            "total_cycles": len(records),
            "passed_cycles": sum(
                r["passed"] for r in records
            ),
            "maximum_formation_error_m": max(
                r["maximum_formation_error_m"]
                for r in records
            ),
            "maximum_d04_deviation_m":
                runner.maximum_deviation,
            "minimum_separation_m": (
                runner.supervisor.minimum_observed
                if math.isfinite(
                    runner.supervisor.minimum_observed
                ) else None
            ),
            "minimum_predicted_separation_m": (
                runner.supervisor.minimum_predicted
                if math.isfinite(
                    runner.supervisor.minimum_predicted
                ) else None
            ),
            "approved": approved,
            "status": (
                "LIVE_PREFLIGHT_PASSED"
                if approved
                else "LIVE_PREFLIGHT_FAILED"
            ),
            "records": records
        }

        Path("data/autonomous_preflight_report.json").write_text(
            json.dumps(report, indent=2)
        )

        print("\nFINAL RESULTS")
        print("Passed cycles:", report["passed_cycles"])
        print("Maximum formation error:",
              report["maximum_formation_error_m"])
        print("Maximum D04 deviation:",
              report["maximum_d04_deviation_m"])
        print("Minimum separation:",
              report["minimum_separation_m"])
        print("Minimum predicted separation:",
              report["minimum_predicted_separation_m"])
        print("STATUS:", report["status"])
        print("REPORT SAVED")
        print("NO FLIGHT COMMANDS EXECUTED")

        assert approved, "Live preflight failed"

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
