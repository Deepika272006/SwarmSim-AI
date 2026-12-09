import asyncio
import time
import json

from pathlib import Path

from backend.app.hybrid.safety.rtf_monitor import (
    RTFMonitor
)


async def main():

    monitor = RTFMonitor()

    report = {
        "status": "FAILED",
        "checks": 0,
        "minimum_rolling_rtf": None,
        "cleanup_ok": False
    }

    await monitor.start()

    try:

        print("WAITING FOR SUSTAINED RTF")

        await monitor.wait_ready()

        print("RTF PREFLIGHT PASSED")

        started = time.monotonic()

        while time.monotonic()-started < 30:

            value = monitor.value()

            if value is None or value < 0.9:

                raise RuntimeError(
                    f"RTF safety violation: {value}"
                )

            report["checks"] += 1

            previous = report["minimum_rolling_rtf"]

            report["minimum_rolling_rtf"] = (
                value if previous is None
                else min(previous, value)
            )

            print(
                f"TIME: {time.monotonic()-started:.1f}s"
                f" | RTF: {value:.4f}"
            )

            await asyncio.sleep(0.5)

        report["status"] = "RTF_MONITOR_PASSED"

    except BaseException as error:

        report["error"] = str(error)

        raise

    finally:

        await monitor.stop()

        report["cleanup_ok"] = True

        report["raw_samples"] = monitor.total_samples

        report["minimum_instantaneous_rtf"] = (
            monitor.minimum
            if monitor.total_samples else None
        )

        path = Path(
            "results/benchmarks/hybrid_rtf.json"
        )

        path.parent.mkdir(
            parents=True, exist_ok=True
        )

        path.write_text(
            json.dumps(
                report, indent=2, allow_nan=False
            )
        )

        print(json.dumps(report, indent=2))

        print("REPORT:", path)


asyncio.run(main())
