import os
import sys
import json
import signal
import subprocess

from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.storage.mission_resume import prepare_resume
from backend.app.storage.mission_checkpoint_manager import (
    MissionCheckpointManager
)
from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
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


MISSION_ID = "CRASH-RECOVERY-TEST"


class CrashCheckpointManager(MissionCheckpointManager):

    def save(self, mission, progress, boundary):

        revision = super().save(
            mission, progress, boundary
        )

        if (
            boundary == "CYCLE_COMPLETED"
            and len(progress.cycles) == 1
        ):
            print(
                "SIMULATING REAL PROCESS CRASH",
                flush=True
            )

            os.kill(os.getpid(), signal.SIGKILL)

        return revision


def writer(database):

    engine = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )

    mission = AutonomousExplorationMission(
        engine, max_cycles=3
    )

    mission.checkpoint_manager = CrashCheckpointManager(
        MISSION_ID, database
    )

    print("WRITER PID:", os.getpid(), flush=True)

    mission.run()

    raise AssertionError("Expected process crash")


def reader(database, report_path):

    print("READER PID:", os.getpid(), flush=True)

    mission, progress, review = prepare_resume(
        MISSION_ID,
        database,
        approve=lambda review: True
    )

    assert review["revision"] == 2
    assert progress.next_cycle_id == 2
    assert mission.stationary()

    def forbidden(*args, **kwargs):
        raise AssertionError("Repeated initialization")

    mission.engine.preflight = forbidden
    mission.engine.takeoff = forbidden

    report = mission.resume(progress)

    Path(report_path).write_text(
        json.dumps({
            "pid": os.getpid(),
            "report": report
        }, indent=2, allow_nan=False)
    )


def main():

    with TemporaryDirectory() as directory:

        database = directory + "/crash.db"
        report_path = directory + "/report.json"

        command = [
            sys.executable,
            "-m",
            "tests.integrated_crash_recovery_test"
        ]

        process = subprocess.Popen(
            command + ["writer", database]
        )

        writer_pid = process.pid

        try:
            status = process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise

        assert status == -signal.SIGKILL

        print("PASS: actual writer process killed")

        store = SwarmCheckpointStore(database)
        saved = store.load(MISSION_ID)

        assert saved is not None

        print("PASS: SQLite checkpoint survived crash")

        assert saved["revision"] == 2

        print("PASS: last committed revision preserved")

        assert saved["state"]["checkpoint_boundary"] == (
            "CYCLE_COMPLETED"
        )

        print("PASS: safe checkpoint boundary preserved")

        original_cycles = saved["state"]["progress"]["cycles"]

        assert len(original_cycles) == 1

        print("PASS: completed cycle survived crash")

        result = subprocess.run(
            command + [
                "reader", database, report_path
            ],
            timeout=300
        )

        assert result.returncode == 0

        print("PASS: independent recovery process succeeded")

        output = json.loads(
            Path(report_path).read_text()
        )

        assert output["pid"] != writer_pid

        print("PASS: recovery used a different process")

        report = output["report"]

        assert report["mission_status"] == "COMPLETED"

        print("PASS: recovered mission completed")

        assert report["cycles_attempted"] == 3

        assert [
            cycle["cycle_id"]
            for cycle in report["cycles"]
        ] == [1, 2, 3]

        print("PASS: no duplicate exploration cycles")

        assert report["cycles"][0] == original_cycles[0]

        print("PASS: original cycle record preserved")

        assert (
            report["cycles"][1]["plan_id"]
            > original_cycles[0]["plan_id"]
        )

        print("PASS: fresh post-crash plan generated")

        assert report["completed_tasks"] == sum(
            len(c["completed_drones"])
            for c in report["cycles"]
        )

        print("PASS: cumulative task accounting verified")

        assert report["minimum_separation_m"] >= 5.0

        print("PASS: collision separation maintained")

        assert report["landing_verified"]

        print("PASS: all ten drones landed")

        final = store.load(MISSION_ID)

        assert final["revision"] == 5
        assert final["state"]["phase"] == "COMPLETED"
        assert final["state"]["checkpoint_boundary"] == (
            "MISSION_FINISHED"
        )

        print("PASS: final durable checkpoint verified")

        print("\nCRASH RECOVERY REPORT")

        for key in (
            "mission_status",
            "cycles_completed",
            "completed_tasks",
            "total_distance_m",
            "coverage_gain_cells",
            "minimum_separation_m",
            "simulation_duration_s",
            "landing_verified"
        ):
            print(f"{key}: {report[key]}")

        print("\nALL 15 CRASH RECOVERY TESTS PASSED")


if __name__ == "__main__":

    if len(sys.argv) == 1:
        main()

    elif sys.argv[1] == "writer":
        writer(sys.argv[2])

    elif sys.argv[1] == "reader":
        reader(sys.argv[2], sys.argv[3])

    else:
        raise ValueError("Unknown execution mode")
