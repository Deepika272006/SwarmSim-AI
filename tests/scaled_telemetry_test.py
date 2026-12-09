import asyncio
import time
import sys
import json
from pathlib import Path

from backend.app.telemetry.telemetry_manager import (
    TelemetryManager
)

COUNT = int(sys.argv[1]) if __name__ == "__main__" and len(sys.argv) > 1 else 1
DURATION = int(sys.argv[2]) if __name__ == "__main__" and len(sys.argv) > 2 else 600

LIMIT = 2.0

FIELDS = {
    "position": "last_heartbeat",
    "velocity": "last_velocity_update",
    "armed": "last_armed_update",
    "in_air": "last_in_air_update"
}


class OptimizedTelemetryManager(TelemetryManager):

    async def connect_drone(self, agent):

        from mavsdk import System

        drone = System(port=agent.grpc_port)

        self.drones[agent.drone_id] = drone

        await drone.connect(
            system_address=(
                f"udpin://0.0.0.0:{agent.udp_port}"
            )
        )

        async for state in drone.core.connection_state():
            if state.is_connected:
                break

        await drone.telemetry.set_rate_position(10.0)
        await drone.telemetry.set_rate_velocity_ned(10.0)
        await drone.telemetry.set_rate_battery(1.0)
        await drone.telemetry.set_rate_in_air(5.0)

        await asyncio.gather(
            self.monitor_connection(drone, agent),
            self.monitor_position(drone, agent),
            self.monitor_battery(drone, agent),
            self.monitor_velocity(drone, agent),
            self.monitor_armed(drone, agent),
            self.monitor_in_air(drone, agent)
        )


async def main():

    manager = OptimizedTelemetryManager(COUNT)
    task = asyncio.create_task(manager.start())

    stats = {
        i: {
            "samples": 0,
            "bad_samples": 0,
            "max_age": dict.fromkeys(FIELDS, 0.0),
            "stale": dict.fromkeys(FIELDS, 0)
        }
        for i in range(1, COUNT + 1)
    }

    completed = False
    cleanup_ok = False

    try:

        print(f"WAITING FOR {COUNT} DRONE(S)")

        deadline = time.monotonic() + 120

        while True:

            if task.done():
                await task
                raise RuntimeError("Manager stopped")

            if all(
                a.connected and all(
                    getattr(a, field) > 0
                    and time.monotonic() - getattr(a, field) <= LIMIT
                    for field in FIELDS.values()
                )
                for a in manager.agents.values()
            ):
                break

            if time.monotonic() > deadline:
                raise RuntimeError("Connection timeout")

            await asyncio.sleep(0.1)

        if any(
            a.armed or a.in_air
            for a in manager.agents.values()
        ):
            raise RuntimeError("Drone not grounded")

        print("ALL DRONES GROUNDED AND DISARMED")
        print(f"TEST DURATION: {DURATION}s")

        start = time.monotonic()
        next_print = 0

        while time.monotonic() - start < DURATION:

            if task.done():
                await task
                raise RuntimeError("Manager stopped")

            now = time.monotonic()

            for i, agent in manager.agents.items():

                if agent.armed or agent.in_air:
                    raise RuntimeError(
                        f"D{i:02d} unexpected flight state"
                    )

                record = stats[i]
                record["samples"] += 1
                bad = not agent.connected

                for name, field in FIELDS.items():

                    stamp = getattr(agent, field)
                    age = now - stamp

                    if stamp > 0:
                        record["max_age"][name] = max(
                            record["max_age"][name], age
                        )

                    if stamp <= 0 or age > LIMIT or age < 0:
                        record["stale"][name] += 1
                        bad = True

                if bad:
                    record["bad_samples"] += 1

            elapsed = now - start

            if elapsed >= next_print:

                print(
                    f"TIME: {elapsed:.1f}/{DURATION}s | "
                    f"BAD SAMPLES: "
                    f"{sum(s['bad_samples'] for s in stats.values())}",
                    flush=True
                )

                next_print += 30

            await asyncio.sleep(0.1)

        completed = True

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        try:
            await manager.shutdown()
            cleanup_ok = True
        finally:

            passed = completed and cleanup_ok and all(
                s["samples"] > 0
                and s["bad_samples"] == 0
                for s in stats.values()
            )

            report = {
                "drone_count": COUNT,
                "completed": completed,
                "cleanup_ok": cleanup_ok,
                "passed": passed,
                "threshold_s": LIMIT,
                "drones": stats
            }

            path = Path(
                f"results/benchmarks/telemetry_{COUNT}_drones.json"
            )

            path.parent.mkdir(
                parents=True, exist_ok=True
            )

            path.write_text(
                json.dumps(report, indent=2)
            )

            print("\n===== FINAL RESULTS =====")
            print(json.dumps(report, indent=2))
            print("REPORT:", path)
            print("TEST:", "PASS" if passed else "FAIL")


if __name__ == "__main__":
    asyncio.run(main())
