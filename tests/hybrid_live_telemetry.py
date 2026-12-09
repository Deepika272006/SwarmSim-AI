import asyncio
import json
import math
import time

from pathlib import Path
from itertools import combinations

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

    task = asyncio.create_task(manager.start())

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

        started = time.monotonic()
        previous = started
        next_print = 0
        duration = 60.0

        while time.monotonic()-started < duration:

            if task.done():
                task.result()
                raise RuntimeError("Telemetry stopped")

            current = time.monotonic()
            dt = current - previous
            previous = current

            if dt > 1:
                raise RuntimeError("Hybrid clock stalled")

            if dt > 0:
                lite.step(dt)

            registry.publish_many([
                adapter.snapshot()
                for adapter in adapters
            ])

            t = time.monotonic()

            revision, states = registry.snapshot()

            assert registry.complete()
            assert len(states) == 10

            report["samples"] += 1

            for drone_id, state in states.items():

                if not state.fresh(t):
                    report["bad_samples"] += 1
                    raise RuntimeError(
                        f"{drone_id}: stale telemetry"
                    )

                if state.armed or state.in_air:
                    raise RuntimeError(
                        f"{drone_id}: unexpected flight"
                    )

                i = int(drone_id[1:])

                north, east = SPAWN_POSITIONS[i]

                error = math.dist(
                    state.pos, (east, north, 0)
                )

                if error > 0.5:
                    raise RuntimeError(
                        f"{drone_id}: spawn mismatch {error}"
                    )

            minimum = min(
                math.dist(a.pos, b.pos)
                for a,b in combinations(states.values(),2)
            )

            old = report["minimum_separation_m"]

            report["minimum_separation_m"] = (
                minimum if old is None
                else min(old, minimum)
            )

            safety = evaluate_swarm(states, t)

            assert safety["pairs_checked"] == 45

            report["pairs_checked"] += 45

            gap = safety["minimum_predicted_gap_m"]

            old_gap = report["minimum_predicted_gap_m"]

            if gap is not None:
                report["minimum_predicted_gap_m"] = (
                    gap if old_gap is None
                    else min(old_gap, gap)
                )

            if not safety["approved"]:
                raise RuntimeError(
                    f"Collision prediction: {safety}"
                )

            elapsed = t-started

            if elapsed >= next_print:

                print(
                    f"TIME: {elapsed:.1f}/60s | "
                    f"PX4: 3 | LITE: 7 | "
                    f"PAIRS: 45 | "
                    f"MIN SEP: {minimum:.3f}m"
                )

                next_print += 10

            await asyncio.sleep(0.1)

        report["status"] = "HYBRID_TELEMETRY_PASSED"

    except BaseException as error:

        report["status"] = "FAILED"
        report["error"] = str(error)
        raise

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        try:

            await manager.shutdown()
            report["cleanup_ok"] = True

        finally:

            path = Path(
                "results/benchmarks/"
                "hybrid_live_telemetry.json"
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
