import asyncio
import json
import math
import time

from pathlib import Path
from itertools import combinations

from backend.app.hybrid.safety.governor import SafetyGovernor

from backend.app.hybrid.mission.resilient_executor import ResilientExecutor
from backend.app.hybrid.safety.rtf_monitor import RTFMonitor

from backend.app.hybrid.adapters.movement import (
    PX4MovementAdapter,
    LiteMovementAdapter
)

from scaled_telemetry_test import (
    OptimizedTelemetryManager
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator,
    SPAWN_POSITIONS
)

from backend.app.hybrid.core.registry import (
    StateRegistry
)

from backend.app.hybrid.core.prediction import (
    evaluate_swarm
)

from backend.app.hybrid.adapters.telemetry_adapters import (
    PX4TelemetryAdapter,
    LiteTelemetryAdapter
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

    manager = OptimizedTelemetryManager(3)

    lite = LightweightSimulator(
        converter, reference
    )

    # Remove duplicate lightweight representations
    # of the three PX4-controlled drones.

    for i in range(1, 4):
        del lite.states[i]
        del lite.agents[i]

    assert set(lite.states) == set(range(4, 11))

    registry = StateRegistry(px4_count=3)

    adapters = [
        PX4TelemetryAdapter(
            i, manager, converter, reference
        )
        for i in range(1, 4)
    ] + [
        LiteTelemetryAdapter(i, lite)
        for i in range(4, 11)
    ]

    task = None
    monitor = RTFMonitor()

    report = {
        "status": "INITIALIZING",
        "px4_count": 3,
        "lite_count": 7,
        "samples": 0,
        "bad_samples": 0,
        "pairs_checked": 0,
        "minimum_separation_m": None,
        "minimum_predicted_gap_m": None,
        "cleanup_ok": False
    }

    try:

        await monitor.start()

        print("RTF SUBPROCESS STARTED BEFORE TELEMETRY")

        task = asyncio.create_task(manager.start())

        deadline = time.monotonic() + 120

        print("CONNECTING THREE PX4 DRONES")

        while True:

            if task.done():
                task.result()
                raise RuntimeError("Telemetry stopped")

            t = time.monotonic()

            ready = all(
                adapter.snapshot().fresh(t)
                for adapter in adapters[:3]
            )

            if ready:
                break

            if t >= deadline:
                raise TimeoutError("PX4 readiness timeout")

            await asyncio.sleep(0.1)

        print("THREE PX4 DRONES CONNECTED")
        print("SEVEN LIGHTWEIGHT DRONES READY")

        governor = SafetyGovernor(registry)

        movement_adapters = [
            PX4MovementAdapter(
                i, manager, converter,
                reference, governor
            )
            for i in range(1, 4)
        ] + [
            LiteMovementAdapter(
                i, lite, governor
            )
            for i in range(4, 11)
        ]

        try:

            await monitor.wait_ready()

            print("CONTINUOUS RTF MONITOR READY")

            executor = ResilientExecutor(
                registry,
                governor,
                movement_adapters,
                lite,
                rtf_monitor=monitor
            )

            executor.refresh()

            for adapter in movement_adapters:
                await adapter.connect()

            print("ALL TEN MOVEMENT ADAPTERS READY")

            print("===== RESILIENT HYBRID EXPLORATION =====")

            try:
                result = await executor.run_swarm_mission()
                report.update(result)
            finally:
                report.update(executor.metrics())

            states = executor.refresh()

            assert all(
                not state.armed
                and not state.in_air
                and abs(state.pos[2]) <= 0.5
                for state in states.values()
            )

            report["all_drones_grounded"] = True

            print("ALL TEN DRONES GROUNDED")

        finally:

            await monitor.stop()

            report["rtf_samples"] = monitor.total_samples

            report["rtf_cleanup_ok"] = True

    except BaseException as error:

        report["status"] = "FAILED"
        report["error"] = str(error)
        raise

    finally:

        if task is not None:

            task.cancel()

            await asyncio.gather(
                task, return_exceptions=True
            )

        await monitor.stop()

        report["rtf_samples"] = monitor.total_samples
        report["rtf_cleanup_ok"] = True

        try:

            await manager.shutdown()
            report["cleanup_ok"] = True

        finally:

            path = Path(
                "results/benchmarks/"
                "hybrid_resilient_exploration.json"
            )

            path.parent.mkdir(
                parents=True, exist_ok=True
            )

            path.write_text(
                json.dumps(
                    report, indent=2, allow_nan=False
                )
            )

            print()
            print("===== HYBRID RESULTS =====")
            print(json.dumps(report, indent=2))
            print("REPORT:", path)


if __name__ == "__main__":
    asyncio.run(main())
