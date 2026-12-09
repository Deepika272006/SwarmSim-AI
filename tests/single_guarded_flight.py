import asyncio
import json
import math
import time
import argparse
from pathlib import Path

from scaled_telemetry_test import OptimizedTelemetryManager

from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mission.flight_supervisor import FlightSupervisor
from backend.app.mission.autonomous_mission_runner import AutonomousMissionRunner
from backend.app.mission.mission_guard import MissionGuard
from backend.app.mission.abort_controller import AbortController


class SingleDroneRunner(AutonomousMissionRunner):

    def __init__(self, manager, converter, reference, task):

        self.manager = manager
        self.converter = converter
        self.reference_altitude = reference
        self.telemetry_task = task

        self.drone_id = 1
        self.drone = manager.drones[1]

        self.start = (8.5, 2.5)
        self.target = self.start

        self.target_altitude = 2.0
        self.corridor_limit = 0.5
        self.prediction_horizon = 1.0

        self.nominal_positions = {1: self.start}

        self.maximum_deviation = 0.0
        self.events = []
        self.started = False
        self.arm_attempted = False
        self.arm_cycles = 0

        self.supervisor = FlightSupervisor(
            converter, reference
        )

        self.supervisor.expected_drone_ids = {1}

        self.supervisor.altitude_limits.update({
            "TAKEOFF": (-0.5, 3.0),
            "NAVIGATION": (1.5, 2.5),
            "LANDING": (-0.5, 3.0)
        })

        self.abort_controller = AbortController(
            self.drone,
            safe_prearm_rejection=self.safe_prearm_rejection
        )

        self.guard = MissionGuard(
            self.safety_check,
            self.abort_controller,
            interval=0.1
        )

    def corridor_deviation(self, north, east):

        return math.hypot(
            north - self.start[0],
            east - self.start[1]
        )

    def safety_check(self):

        if self.telemetry_task.done():
            self.supervisor.aborted = True
            return False

        return super().safety_check()

    def armed_grounded(self):

        agent = self.manager.agents[1]
        _, _, altitude = self.position()

        return (
            agent.armed
            and not agent.in_air
            and abs(altitude) <= 0.5
            and math.hypot(
                agent.velocity_north,
                agent.velocity_east,
                agent.velocity_down
            ) <= 0.3
        )

    async def command(self, action):

        if not self.safety_check():
            raise RuntimeError("Command safety rejected")

        await asyncio.wait_for(action(), timeout=15)

    async def arm_verified(self):

        await self.wait_until(
            self.stationary_before_arm,
            timeout=20,
            settling_time=2
        )

        await self.verify_prearm_health()

        if not self.stationary_before_arm():
            raise RuntimeError("Unsafe before arm")

        self.arm_attempted = True

        await self.command(self.drone.action.arm)

        await self.wait_until(
            self.armed_grounded,
            timeout=10
        )

    async def operation(self):

        self.supervisor.set_phase("TAKEOFF")

        for cycle in range(1, 11):

            print(f"\nARM/DISARM CYCLE {cycle}/10")

            await self.arm_verified()

            if not self.armed_grounded():
                raise RuntimeError("Disarm rejected")

            await self.command(self.drone.action.disarm)

            await self.wait_until(
                self.stationary_before_arm,
                timeout=20,
                settling_time=2
            )

            self.arm_cycles += 1

            self.record(f"ARM_CYCLE_{cycle}_PASSED")

        print("\nALL TEN ARM/DISARM CYCLES PASSED")

        await self.command(
            lambda: self.drone.action.set_takeoff_altitude(2.0)
        )

        await self.arm_verified()

        await self.command(self.drone.action.takeoff)

        self.record("TAKEOFF_ACCEPTED")

        await self.wait_until(
            self.hover_ready,
            timeout=90,
            settling_time=3
        )

        self.supervisor.set_phase("NAVIGATION")

        self.record("TWO_METRE_HOVER_REACHED")

        await self.wait_until(
            self.hover_ready,
            timeout=40,
            settling_time=10
        )

        self.record("TEN_SECOND_STABLE_HOVER")

        self.supervisor.set_phase("LANDING")

        await self.command(self.drone.action.land)

        await self.wait_until(
            self.stationary_before_arm,
            timeout=120,
            settling_time=3
        )

        self.supervisor.set_phase("COMPLETE")

        if not self.safety_check():
            raise RuntimeError("Final verification failed")

        self.record("LANDED_AND_DISARMED")

        return {"status": "MISSION_COMPLETED"}


async def rtf_gate():

    process = await asyncio.create_subprocess_exec(
        "gz", "topic", "-e", "-t", "/stats",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL
    )

    windows = [[] for _ in range(5)]
    started = time.monotonic()
    deadline = started + 15

    try:

        while time.monotonic() < deadline:

            remaining = deadline - time.monotonic()

            try:
                line = await asyncio.wait_for(
                    process.stdout.readline(),
                    timeout=max(0.01, remaining)
                )
            except asyncio.TimeoutError:
                break

            if not line:
                break

            text = line.decode().strip()

            if text.startswith("real_time_factor:"):

                value = float(text.split(":")[1])

                if not math.isfinite(value) or value < 0:
                    raise RuntimeError("Invalid RTF sample")

                elapsed = time.monotonic() - started
                index = min(4, int(elapsed / 3))

                windows[index].append(value)

    finally:

        if process.returncode is None:
            process.terminate()

        try:
            await asyncio.wait_for(
                process.communicate(), timeout=5
            )
        except asyncio.TimeoutError:
            process.kill()
            await process.communicate()

    means = []

    for index, samples in enumerate(windows, 1):

        if len(samples) < 10:
            raise RuntimeError("Insufficient RTF data")

        mean = sum(samples) / len(samples)
        means.append(mean)

        print(
            f"RTF WINDOW {index}/5 | "
            f"Mean={mean:.3f} | "
            f"Min={min(samples):.3f} | "
            f"Samples={len(samples)}"
        )

    if not all(value >= 0.9 for value in means):
        raise RuntimeError("Sustained RTF gate rejected")

    print("SUSTAINED RTF GATE PASSED")


async def main(execute):

    origin = json.loads(
        Path("simulation/configs/mission_origin.json").read_text()
    )

    reference = json.loads(
        Path("simulation/configs/altitude_reference.json").read_text()
    )["reference_altitude_m"]

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = OptimizedTelemetryManager(1)
    task = asyncio.create_task(manager.start())

    runner = None

    report = {
        "status": "INITIALIZING",
        "execute": execute,
        "cleanup_ok": False
    }

    try:

        deadline = time.monotonic() + 120

        while True:

            if task.done():
                task.result()
                raise RuntimeError("Telemetry stopped")

            agent = manager.agents[1]
            now = time.monotonic()

            timestamps = (
                agent.last_heartbeat,
                agent.last_velocity_update,
                agent.last_armed_update,
                agent.last_in_air_update
            )

            if (
                agent.connected
                and not agent.armed
                and not agent.in_air
                and all(
                    stamp > 0
                    and 0 <= now-stamp <= 2
                    for stamp in timestamps
                )
            ):
                break

            if now >= deadline:
                raise RuntimeError("Readiness timeout")

            await asyncio.sleep(0.1)

        runner = SingleDroneRunner(
            manager, converter, reference, task
        )

        print("D01 TELEMETRY READY")

        await rtf_gate()

        for _ in range(40):

            if not (
                runner.safety_check()
                and runner.stationary_before_arm()
            ):
                raise RuntimeError("Preflight rejected")

            await asyncio.sleep(0.25)

        await runner.verify_prearm_health()

        if not runner.safety_check():
            raise RuntimeError("Final preflight rejected")

        print("PREFLIGHT PASSED")

        if execute:

            await runner.execute()
            report["status"] = "MISSION_COMPLETED"

        else:

            report["status"] = "DRY_RUN_PASSED"
            print("NO FLIGHT COMMANDS EXECUTED")

    except (Exception, asyncio.CancelledError) as error:

        report["status"] = "FAILED"
        report["error"] = str(error)

        raise

    finally:

        if runner is not None:

            report.update({
                "arm_cycles": runner.arm_cycles,
                "events": runner.events,
                "abort_reasons": runner.supervisor.abort_reasons,
                "recovery": runner.abort_controller.result,
                "maximum_deviation_m": runner.maximum_deviation
            })

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        try:

            await manager.shutdown()
            report["cleanup_ok"] = True

        finally:

            path = Path(
                "results/benchmarks/single_guarded_flight.json"
                if execute else
                "results/benchmarks/single_guarded_dry_run.json"
            )

            path.parent.mkdir(
                parents=True, exist_ok=True
            )

            path.write_text(
                json.dumps(report, indent=2, allow_nan=False)
            )

            print("\n===== FINAL RESULTS =====")
            print(json.dumps(report, indent=2))
            print("REPORT:", path)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--execute", action="store_true"
    )

    args = parser.parse_args()

    asyncio.run(main(args.execute))
