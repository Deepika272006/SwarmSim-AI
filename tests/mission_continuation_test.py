from tempfile import TemporaryDirectory

from backend.app.storage.mission_resume import prepare_resume
from backend.app.storage.mission_checkpoint_manager import (
    MissionCheckpointManager
)
from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)
from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)
from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)


class SimulatedInterruption(BaseException):
    pass


class InterruptingCheckpointManager(MissionCheckpointManager):

    def save(self, mission, progress, boundary):

        revision = super().save(
            mission, progress, boundary
        )

        if (
            boundary == "CYCLE_COMPLETED"
            and len(progress.cycles) == 1
        ):
            raise SimulatedInterruption(
                "Interrupted after durable checkpoint"
            )

        return revision


def main():

    with TemporaryDirectory() as directory:

        db = directory + "/continuation.db"

        e = UnifiedMissionEngine(
            CoordinateConverter(47.3979709, 8.5461636),
            488.218,
            continuous_mode=True,
            autonomous_exploration=True
        )

        mission = AutonomousExplorationMission(
            e, max_cycles=3
        )

        manager = InterruptingCheckpointManager(
            "CONTINUATION-TEST", db
        )

        mission.checkpoint_manager = manager

        try:
            mission.run()

        except SimulatedInterruption:
            print("PASS: mission interrupted after cycle 1")

        else:
            raise AssertionError("Interruption not triggered")

        saved = manager.latest()

        assert saved["revision"] == 2
        assert saved["state"]["checkpoint_boundary"] == (
            "CYCLE_COMPLETED"
        )

        print("PASS: durable cycle checkpoint available")

        restored, progress, review = prepare_resume(
            "CONTINUATION-TEST",
            db,
            approve=lambda review: True
        )

        assert progress.next_cycle_id == 2
        assert len(progress.cycles) == 1

        print("PASS: continuation starts at cycle 2")

        original_cycle = progress.capture()["cycles"][0]
        original_tasks = progress.completed_tasks
        original_distance = progress.total_distance
        original_plan = progress.previous_plan_id
        original_clock = restored.engine.sim.simulation_time

        assert restored.stationary()
        assert restored.engine.get_exploration_plan() is None

        print("PASS: stationary restoration with no stale plan")

        def forbidden(*args, **kwargs):
            raise AssertionError(
                "Preflight or takeoff repeated during resume"
            )

        restored.engine.preflight = forbidden
        restored.engine.takeoff = forbidden

        report = restored.resume(progress)

        assert report["mission_status"] == "COMPLETED"

        print("PASS: resumed mission completed")
        print("PASS: preflight and takeoff not repeated")

        assert report["cycles_attempted"] == 3

        assert [
            cycle["cycle_id"]
            for cycle in report["cycles"]
        ] == [1, 2, 3]

        print("PASS: all three cycles recorded exactly once")

        assert report["cycles"][0] == original_cycle

        print("PASS: original completed cycle preserved")

        assert report["cycles"][1]["plan_id"] > original_plan

        print("PASS: fresh exploration plan generated")

        assert report["completed_tasks"] > original_tasks
        assert report["total_distance_m"] > original_distance

        print("PASS: cumulative mission metrics retained")

        assert (
            restored.engine.sim.simulation_time
            > original_clock
        )

        print("PASS: simulation clock continued")

        assert report["minimum_separation_m"] >= 5.0
        assert not restored.executor.runtime_monitor.latched

        print("PASS: resumed mission remained safe")

        assert report["landing_verified"]

        print("PASS: all ten drones landed safely")

        latest = restored.checkpoint_manager.latest()

        assert latest["revision"] == 5
        assert latest["state"]["phase"] == "COMPLETED"
        assert latest["state"]["checkpoint_boundary"] == (
            "MISSION_FINISHED"
        )

        print("PASS: checkpoint revisions continued to 5")

        try:
            restored.resume(progress)

        except PermissionError:
            print("PASS: continuation approval cannot be reused")

        else:
            raise AssertionError("Duplicate continuation accepted")

        print("\nFINAL MISSION REPORT")

        for key in (
            "mission_status",
            "termination_reason",
            "cycles_attempted",
            "cycles_completed",
            "completed_tasks",
            "total_distance_m",
            "coverage_gain_cells",
            "minimum_separation_m",
            "simulation_duration_s",
            "landing_verified"
        ):
            print(f"{key}: {report[key]}")

        print("\nALL 15 MISSION CONTINUATION TESTS PASSED")


if __name__ == "__main__":
    main()
