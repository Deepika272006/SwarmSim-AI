import argparse
import asyncio
import json
import math
import time

from pathlib import Path

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mission.autonomous_mission_runner import AutonomousMissionRunner


async def main(execute):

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

    if not (
        corridor["approved"]
        and corridor["active_drone"] == 4
        and corridor["validated_pairs"] == 9
        and corridor["remaining_map_clearance_m"] >= 1.5
        and corridor["minimum_conservative_separation_m"] >= 6.0
        and route["approved"]
        and route["start"] == [20.5, 2.5]
        and route["target"] == [21.5, 2.5]
    ):
        raise RuntimeError("Route approval rejected")

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = TelemetryManager(10)
    task = asyncio.create_task(manager.start())

    runner = None

    report = {
        "mode": "EXECUTION" if execute else "DRY_RUN",
        "drone_id": 4,
        "status": "INITIALIZING",
        "preflight_cycles": 0
    }

    print("=" * 60)
    print("SWARMSIM AI - GUARDED AUTONOMOUS MISSION")
    print("MODE:", report["mode"])
    print("=" * 60)

    def ready():

        now = time.monotonic()

        return (
            set(manager.agents) == set(range(1, 11))
            and set(manager.drones) == set(range(1, 11))
            and all(
                a.connected
                and not a.armed
                and not a.in_air
                and 0 <= a.heartbeat_age() <= 2
                and 0 <= now-a.last_velocity_update <= 2
                and 0 <= now-a.last_armed_update <= 2
                and 0 <= now-a.last_in_air_update <= 2
                for a in manager.agents.values()
            )
        )

    try:

        deadline = time.monotonic() + 180

        print("Waiting for all ten drones...")

        while not ready():

            if task.done():
                task.result()
                raise RuntimeError("Telemetry manager stopped")

            if time.monotonic() > deadline:
                raise TimeoutError("Preflight timeout")

            await asyncio.sleep(0.25)

        runner = AutonomousMissionRunner(
            manager, converter, reference
        )

        original_safety_check = runner.safety_check

        def monitored_safety_check():

            if task.done():

                runner.supervisor.aborted = True

                reason = "Telemetry manager stopped"

                if reason not in runner.supervisor.abort_reasons:
                    runner.supervisor.abort_reasons.append(reason)

                return False

            return original_safety_check()

        runner.safety_check = monitored_safety_check
        runner.guard.safety_check = monitored_safety_check

        print("ALL TEN DRONES READY")

        def preflight_check():

            if task.done() or not ready():
                return False

            for agent in manager.agents.values():

                speed = math.sqrt(
                    agent.velocity_north**2
                    + agent.velocity_east**2
                    + agent.velocity_down**2
                )

                if not math.isfinite(speed) or speed > 0.3:
                    return False

            return runner.safety_check()

        for cycle in range(1, 41):

            if not preflight_check():
                raise RuntimeError("Preflight rejected")

            result = runner.supervisor.last_result

            if (
                result["validated_pairs"] != 45
                or result["predicted_pairs"] != 45
            ):
                raise RuntimeError("Incomplete pair validation")

            report["preflight_cycles"] = cycle

            if cycle == 1 or cycle % 4 == 0:

                print(
                    f"Preflight {cycle:02d}/40 | "
                    f"Current: "
                    f"{result['minimum_separation_m']:.3f} m | "
                    f"Predicted: "
                    f"{result['minimum_predicted_separation_m']:.3f} m"
                )

            await asyncio.sleep(0.25)

        print("SAME-SESSION PREFLIGHT PASSED")

        if not execute:

            report["status"] = "DRY_RUN_PASSED"

            print("FLIGHT EXECUTION DISABLED")
            print("NO FLIGHT COMMANDS EXECUTED")

            return

        if not preflight_check():
            raise RuntimeError("Final preflight rejected")

        print("STARTING D04 AUTONOMOUS MISSION")

        report["mission"] = await runner.execute()
        report["status"] = "MISSION_COMPLETED"

    except (Exception, asyncio.CancelledError) as error:

        report["status"] = "MISSION_FAILED"
        report["error"] = str(error)

        if runner is not None:

            report["abort_reasons"] = (
                runner.supervisor.abort_reasons
            )

            report["recovery"] = (
                runner.abort_controller.result
            )

        raise

    finally:

        if runner is not None:

            report["events"] = runner.events

            report["maximum_corridor_deviation_m"] = (
                runner.maximum_deviation
            )

            for key, value in [
                ("minimum_separation_m",
                 runner.supervisor.minimum_observed),
                ("minimum_predicted_separation_m",
                 runner.supervisor.minimum_predicted)
            ]:

                report[key] = (
                    value if math.isfinite(value) else None
                )

        output = Path(
            "data/d04_live_mission_report.json"
            if execute
            else "data/d04_dry_run_report.json"
        )

        output.write_text(
            json.dumps(report, indent=2, allow_nan=False)
        )

        print("\nFINAL STATUS:", report["status"])
        print("REPORT SAVED:", output)

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        await manager.shutdown()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--execute",
        action="store_true"
    )

    args = parser.parse_args()

    asyncio.run(main(args.execute))
