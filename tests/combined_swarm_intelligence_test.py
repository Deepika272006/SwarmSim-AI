from tempfile import TemporaryDirectory
from copy import deepcopy

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)
from backend.app.storage.swarm_state_serializer import restore


def main():

    with TemporaryDirectory() as directory:

        config = MissionConfiguration(
            "COMBINED-SWARM-TEST",
            max_cycles=3,
            enable_recovery=True,
            enable_network_healing=True,
            enable_checkpoints=True
        )

        orchestrator = UnifiedMissionOrchestrator(
            config,
            database=directory + "/combined.db",
            approve_recovery=lambda request: True,
            approve_relay=lambda request: True
        )

        engine = orchestrator.engine

        original_step = engine.step

        fault = {
            "injected": False,
            "position": None,
            "time": None,
            "exploration_steps": 0
        }

        def step_with_failure(dt=0.1):

            if (
                engine.phase == "EXPLORATION"
                and orchestrator.mission.executor.running
                and not fault["injected"]
            ):

                fault["exploration_steps"] += 1

                if fault["exploration_steps"] >= 40:

                    engine.sim.inject_failure(6)

                    s = engine.sim.states[6]

                    fault["injected"] = True
                    fault["position"] = (
                        s.north, s.east, s.altitude
                    )
                    fault["time"] = (
                        engine.sim.simulation_time
                    )

                    print(
                        "FAULT INJECTED: D06",
                        flush=True
                    )

            return original_step(dt)

        engine.step = step_with_failure

        report = orchestrator.run()

        assert fault["injected"]

        print("PASS: drone failure injected")

        assert report["recoveries"]

        print("PASS: swarm recovery activated")

        assert 6 in report["isolated_drones"]

        print("PASS: failed drone isolated")

        failed = engine.sim.states[6]

        assert failed.failed

        assert (
            failed.north,
            failed.east,
            failed.altitude
        ) == fault["position"]

        print("PASS: failed drone remained stationary")

        assert any(
            c["status"] == "EXECUTION_INTERRUPTED"
            for c in report["cycles"]
        )

        print("PASS: interrupted cycle recorded")

        assert report["cycles_completed"] >= 1
        assert report["completed_tasks"] > 0

        print("PASS: healthy drones continued exploration")

        assert report["network_healing"]

        print("PASS: network healing evaluated")

        assert any(
            h["category"] == "RECOVERY"
            and h["approved"]
            for h in report["approval_history"]
        )

        print("PASS: recovery approval recorded")

        assert any(
            h["category"] == "NETWORK_HEALING"
            and h["approved"]
            for h in report["approval_history"]
        )

        print("PASS: relay approval recorded")

        assert report["minimum_separation_m"] >= 5.0

        print("PASS: collision separation maintained")

        assert report["mission_status"] == "COMPLETED"

        print("PASS: combined mission completed")

        assert report["healthy_landing_verified"]

        print("PASS: all healthy drones landed")

        assert not report["landing_verified"]

        print("PASS: no false full-swarm landing claim")

        manager = orchestrator.checkpoint_manager

        assert any(
            h["boundary"] == "RECOVERY_COMPLETED"
            for h in manager.history
        )

        print("PASS: recovery checkpoint saved")

        latest = manager.latest()

        assert latest["state"]["checkpoint_boundary"] == (
            "MISSION_FINISHED"
        )

        print("PASS: final checkpoint persisted")

        restored, progress = restore(latest["state"])

        assert restored.engine.sim.states[6].failed
        assert 6 in restored.executor.isolated

        print("PASS: persistent failure isolation restored")

        assert progress.completed_tasks == (
            report["completed_tasks"]
        )

        assert progress.completed_cycles == (
            report["cycles_completed"]
        )

        print("PASS: persistent mission progress restored")

        print("\nCOMBINED INTELLIGENCE REPORT")

        for key in (
            "mission_id",
            "mission_status",
            "termination_reason",
            "cycles_attempted",
            "cycles_completed",
            "completed_tasks",
            "coverage_gain_cells",
            "total_distance_m",
            "minimum_separation_m",
            "isolated_drones",
            "checkpoint_revision",
            "healthy_landing_verified",
            "landing_verified"
        ):
            print(f"{key}: {report[key]}")

        print("\nCHECKPOINT HISTORY")

        for item in manager.history:
            print(item)

        print("\nNETWORK HEALING HISTORY")

        for item in report["network_healing"]:
            print(item)

    print("\nALL 17 COMBINED INTELLIGENCE TESTS PASSED")


if __name__ == "__main__":
    main()
