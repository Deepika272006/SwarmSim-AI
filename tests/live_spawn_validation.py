import json
import math

from pathlib import Path


def main():

    config = json.loads(
        Path(
            "simulation/configs/optimized_spawn.json"
        ).read_text()
    )

    live = json.loads(
        Path(
            "data/live_formation_positions.json"
        ).read_text()
    )

    planned = {
        p["drone_id"]: p
        for p in config["positions"]
    }

    actual = {
        p["drone_id"]: p
        for p in live["positions"]
    }

    assert len(planned) == 10
    assert set(planned) == set(actual)
    assert live["all_grounded_and_disarmed"]

    tolerance = 0.5

    print("="*60)
    print("SWARMSIM AI - LIVE SPAWN VALIDATION")
    print("="*60)

    results = []

    for d in sorted(planned):

        p = planned[d]
        a = actual[d]

        error = math.hypot(
            p["north"] - a["north"],
            p["east"] - a["east"]
        )

        passed = error <= tolerance

        results.append({
            "drone_id": d,
            "planned_north": p["north"],
            "planned_east": p["east"],
            "actual_north": a["north"],
            "actual_east": a["east"],
            "position_error_m": error,
            "passed": passed
        })

        print(
            f"D{d:02d} | "
            f"Position error: {error:.4f} m | "
            f"{'PASSED' if passed else 'FAILED'}"
        )

    errors = [
        r["position_error_m"]
        for r in results
    ]

    minimum = min(
        math.hypot(
            a["north"] - b["north"],
            a["east"] - b["east"]
        )
        for i, a in enumerate(live["positions"])
        for b in live["positions"][i+1:]
    )

    approved = (
        all(r["passed"] for r in results)
        and minimum >= 8.5
        and live["pairs_below_5m"] == 0
    )

    print("\nVALIDATION STATISTICS")

    print("Total drones:", len(results))
    print("Passed:", sum(r["passed"] for r in results))
    print("Average error:", round(sum(errors)/10, 4), "m")
    print("Maximum error:", round(max(errors), 4), "m")
    print("Minimum separation:", round(minimum, 4), "m")
    print("Position tolerance:", tolerance, "m")

    report = {
        "results": results,
        "average_error_m": sum(errors)/10,
        "maximum_error_m": max(errors),
        "minimum_separation_m": minimum,
        "position_tolerance_m": tolerance,
        "status": (
            "SPAWN_VALIDATED"
            if approved else
            "SPAWN_VALIDATION_FAILED"
        )
    }

    Path(
        "data/live_spawn_validation.json"
    ).write_text(
        json.dumps(report, indent=2)
    )

    print("\nSTATUS:", report["status"])
    print("NO FLIGHT COMMANDS EXECUTED")

    assert approved


if __name__ == "__main__":
    main()
