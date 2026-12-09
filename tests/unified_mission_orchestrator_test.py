from tempfile import TemporaryDirectory

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)


def main():

    with TemporaryDirectory() as directory:

        config = MissionConfiguration(
            "ORCHESTRATOR-TEST",
            max_cycles=1,
            enable_recovery=False,
            enable_network_healing=False
        )

        orchestrator = UnifiedMissionOrchestrator(
            config,
            database=directory + "/missions.db"
        )

        snapshot = orchestrator.snapshot()

        assert snapshot["status"] == "READY"
        assert snapshot["phase"] == "IDLE"

        print("PASS: orchestrator initialized")

        assert len(snapshot["drones"]) == 10

        print("PASS: ten drones available")

        assert snapshot["configuration"] == config.to_dict()

        print("PASS: validated configuration connected")

        assert snapshot["checkpoint_revision"] == 0

        print("PASS: checkpoint manager connected")

        report = orchestrator.run()

        assert report["mission_status"] == "COMPLETED"

        print("PASS: unified autonomous mission completed")

        assert report["cycles_completed"] == 1
        assert report["completed_tasks"] > 0

        print("PASS: exploration executed")

        assert report["minimum_separation_m"] >= 5.0

        print("PASS: safety separation maintained")

        assert report["landing_verified"]

        print("PASS: all drones landed safely")

        assert report["checkpoint_revision"] == 3

        print("PASS: automatic checkpoints saved")

        assert report["network_healing"] == []
        assert report["recoveries"] == []

        print("PASS: disabled features remained inactive")

        assert orchestrator.snapshot()["status"] == (
            "COMPLETED"
        )

        print("PASS: final status available")

        try:
            orchestrator.run()
        except RuntimeError:
            print("PASS: duplicate execution rejected")
        else:
            raise AssertionError("Duplicate execution")

        disabled = UnifiedMissionOrchestrator(
            MissionConfiguration(
                "NO-CHECKPOINTS",
                max_cycles=1,
                enable_checkpoints=False
            ),
            database=directory + "/disabled.db"
        )

        assert disabled.checkpoint_manager is None
        assert disabled.mission.checkpoint_manager is None

        print("PASS: checkpoint feature can be disabled")

        request = {"drone_id": 6}

        review = orchestrator.approval_wrapper(
            "TEST", lambda request: True
        )

        assert review(request) is True

        assert orchestrator.approval_history[-1][
            "approved"
        ] is True

        print("PASS: approval decisions recorded")

        print("\nORCHESTRATOR MISSION REPORT")

        for key in (
            "mission_id",
            "mission_status",
            "completed_tasks",
            "total_distance_m",
            "coverage_gain_cells",
            "minimum_separation_m",
            "checkpoint_revision",
            "landing_verified"
        ):
            print(f"{key}: {report[key]}")

    print("\nALL 14 ORCHESTRATOR TESTS PASSED")


if __name__ == "__main__":
    main()
