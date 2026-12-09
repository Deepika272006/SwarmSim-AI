import csv
import json
import time
import traceback
from pathlib import Path
from uuid import uuid4

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)

from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)


OUTPUT = Path("results/benchmarks")
OUTPUT.mkdir(parents=True, exist_ok=True)

FAILURE_DRONE = 6
FAILURE_STEP = 40

SCENARIOS = [
    {
        "name": "A_BASELINE",
        "failure": False,
        "recovery": False,
        "healing": False
    },
    {
        "name": "B_UNPROTECTED",
        "failure": True,
        "recovery": False,
        "healing": False
    },
    {
        "name": "C_RECOVERY_ONLY",
        "failure": True,
        "recovery": True,
        "healing": False
    },
    {
        "name": "D_FULL_SWARMSIM",
        "failure": True,
        "recovery": True,
        "healing": True
    }
]


def run_scenario(scenario):

    name = scenario["name"]

    print("\n" + "=" * 65, flush=True)
    print("RUNNING:", name, flush=True)
    print("=" * 65, flush=True)

    config = MissionConfiguration(
        mission_id="BENCH-" + uuid4().hex[:12],
        drone_count=10,
        mission_altitude=10.0,
        minimum_separation=5.0,
        max_cycles=3,
        max_idle_cycles=3,
        max_recoveries=2,
        replan_interval=5.0,
        enable_recovery=scenario["recovery"],
        enable_network_healing=scenario["healing"],
        enable_checkpoints=False
    )

    orchestrator = UnifiedMissionOrchestrator(
        config,
        database=str(OUTPUT / "benchmark.db"),
        approve_recovery=lambda report: scenario["recovery"],
        approve_relay=lambda report: scenario["healing"]
    )

    engine = orchestrator.engine
    original_step = engine.step

    injection = {
        "injected": False,
        "execution_steps": 0,
        "simulation_time": None
    }

    def controlled_step(*args, **kwargs):

        if (
            scenario["failure"]
            and not injection["injected"]
            and engine.phase == "EXPLORATION"
            and orchestrator.mission.executor.running
        ):

            injection["execution_steps"] += 1

            if injection["execution_steps"] == FAILURE_STEP:

                state = engine.sim.states[FAILURE_DRONE]

                state.failed = True

                state.target_north = state.north
                state.target_east = state.east
                state.target_altitude = state.altitude

                state.velocity_north = 0.0
                state.velocity_east = 0.0
                state.velocity_down = 0.0

                injection["injected"] = True

                injection["simulation_time"] = (
                    engine.sim.simulation_time
                )

                print(
                    "FAILURE INJECTED: D06",
                    "AT STEP:", FAILURE_STEP,
                    "SIM TIME:", injection["simulation_time"],
                    flush=True
                )

        return original_step(*args, **kwargs)

    engine.step = controlled_step

    started = time.perf_counter()

    error = None

    try:
        report = orchestrator.run()

    except Exception as exc:

        error = str(exc)

        report = {
            "mission_status": "ERROR",
            "error": error,
            "traceback": traceback.format_exc()
        }

    elapsed = time.perf_counter() - started

    recoveries = report.get("recoveries", [])
    healing = report.get("network_healing", [])

    initial = report.get(
        "initial_coverage", {}
    ).get("observed_cells")

    final = report.get(
        "final_coverage", {}
    ).get("observed_cells")

    gain = report.get("coverage_gain_cells")

    growth = (
        round(100 * gain / initial, 2)
        if initial and gain is not None
        else None
    )

    runtime = report.get(
        "executor_metrics", {}
    ).get("runtime_safety", {})

    row = {
        "scenario": name,
        "status": report.get("mission_status"),
        "termination_reason": report.get("termination_reason"),
        "failure_enabled": scenario["failure"],
        "failure_injected": injection["injected"],
        "failure_simulation_time_s": injection["simulation_time"],
        "recovery_enabled": scenario["recovery"],
        "network_healing_enabled": scenario["healing"],
        "cycles_attempted": report.get("cycles_attempted"),
        "cycles_completed": report.get("cycles_completed"),
        "completed_tasks": report.get("completed_tasks"),
        "initial_cells": initial,
        "final_cells": final,
        "coverage_gain_cells": gain,
        "coverage_growth_percent": growth,
        "final_map_coverage_percent": (
            round(100 * final / 40000, 2)
            if final is not None else None
        ),
        "minimum_separation_m": report.get(
            "minimum_separation_m"
        ),
        "distance_m": report.get("total_distance_m"),
        "simulation_duration_s": report.get(
            "simulation_duration_s"
        ),
        "wall_clock_duration_s": round(elapsed, 3),
        "verified_recoveries": sum(
            bool(r.get("verified") and r.get("approved"))
            for r in recoveries
        ),
        "network_healing_attempts": len(healing),
        "successful_healing_attempts": sum(
            len(h["partitions_after"]) <
            len(h["partitions_before"])
            for h in healing
        ),
        "relay_moves": sum(
            len(h.get("moves", []))
            for h in healing
        ),
        "last_healing_partitions_before": (
            len(healing[-1]["partitions_before"])
            if healing else None
        ),
        "last_healing_partitions_after": (
            len(healing[-1]["partitions_after"])
            if healing else None
        ),
        "last_healing_completeness_before": (
            healing[-1].get("completeness_before_percent")
            if healing else None
        ),
        "last_healing_completeness_after": (
            healing[-1].get("completeness_after_percent")
            if healing else None
        ),
        "safety_checks": runtime.get("safety_checks"),
        "approved_safety_steps": runtime.get("approved_steps"),
        "rejected_safety_steps": runtime.get("rejected_steps"),
        "emergency_holds": runtime.get("emergency_holds"),
        "healthy_landing_verified": report.get(
            "healthy_landing_verified"
        ),
        "full_landing_verified": report.get(
            "landing_verified"
        ),
        "error": error
    }

    if scenario["failure"] and not injection["injected"]:
        row["benchmark_valid"] = False
        row["validation_issue"] = "FAILURE_NOT_INJECTED"

    elif error:
        row["benchmark_valid"] = False
        row["validation_issue"] = "EXECUTION_EXCEPTION"

    else:
        row["benchmark_valid"] = True
        row["validation_issue"] = None

    detail = {
        "scenario": scenario,
        "injection": injection,
        "summary": row,
        "report": report
    }

    (OUTPUT / (name + ".json")).write_text(
        json.dumps(detail, indent=2)
    )

    print("\nSCENARIO RESULT:", flush=True)
    print(json.dumps(row, indent=2), flush=True)

    return row


def save_results(rows):

    (OUTPUT / "comparison.json").write_text(
        json.dumps(rows, indent=2)
    )

    with (OUTPUT / "comparison.csv").open(
        "w", newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()
        writer.writerows(rows)


def main():

    rows = []

    print("SWARMSIM AI - COMPARATIVE BENCHMARK")
    print("Scenarios:", len(SCENARIOS))
    print("Drones: 10")
    print("Failure drone: D06")
    print("Failure execution step:", FAILURE_STEP)
    print("Checkpoints: disabled for all scenarios")

    for scenario in SCENARIOS:

        row = run_scenario(scenario)

        rows.append(row)

        save_results(rows)

    print("\n" + "=" * 100)
    print("FINAL BENCHMARK COMPARISON")
    print("=" * 100)

    print(
        f"{'SCENARIO':24}"
        f"{'STATUS':15}"
        f"{'TASKS':8}"
        f"{'GAIN':10}"
        f"{'MIN SEP':12}"
        f"{'SIM TIME':12}"
    )

    for r in rows:

        print(
            f"{r['scenario']:24}"
            f"{str(r['status']):15}"
            f"{str(r['completed_tasks']):8}"
            f"{str(r['coverage_gain_cells']):10}"
            f"{str(r['minimum_separation_m'])[:8]:12}"
            f"{str(r['simulation_duration_s'])[:8]:12}"
        )

    print("\nRESULTS SAVED TO:", OUTPUT)
    print(
        "VALID SCENARIOS:",
        sum(r["benchmark_valid"] for r in rows),
        "/",
        len(rows)
    )

    print("BENCHMARK EXECUTION FINISHED")


if __name__ == "__main__":
    main()
