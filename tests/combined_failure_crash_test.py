import os
import sys
import signal
import tempfile
import subprocess

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)
from backend.app.storage.mission_resume import prepare_resume
from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
)

MISSION_ID = "FINAL-FAILURE-CRASH"


def worker(database):

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            MISSION_ID,
            max_cycles=3,
            enable_network_healing=False
        ),
        database=database,
        approve_recovery=lambda report: True
    )

    mission = orchestrator.mission
    engine = mission.engine

    original_step = engine.step
    original_save = mission.checkpoint_manager.save

    counter = 0
    injected = False

    def step(*args, **kwargs):

        nonlocal counter, injected

        if (
            engine.phase == "EXPLORATION"
            and mission.executor.running
            and not injected
        ):
            counter += 1

            if counter == 40:
                state = engine.sim.states[6]

                state.failed = True

                state.target_north = state.north
                state.target_east = state.east
                state.target_altitude = state.altitude

                state.velocity_north = 0.0
                state.velocity_east = 0.0
                state.velocity_down = 0.0

                injected = True

                print("INJECTED FAILURE: D06", flush=True)

        return original_step(*args, **kwargs)

    def save(*args, **kwargs):

        revision = original_save(*args, **kwargs)

        latest = mission.checkpoint_manager.latest()

        if (
            latest["state"]["checkpoint_boundary"]
            == "RECOVERY_COMPLETED"
        ):
            print(
                "DURABLE RECOVERY CHECKPOINT SAVED",
                flush=True
            )

            os.kill(os.getpid(), signal.SIGKILL)

        return revision

    engine.step = step
    mission.checkpoint_manager.save = save

    orchestrator.run()

    raise AssertionError("Expected process termination")


def main():

    with tempfile.TemporaryDirectory() as directory:

        database = os.path.join(directory, "mission.db")

        process = subprocess.run(
            [
                sys.executable,
                "-u",
                "-m",
                "tests.combined_failure_crash_test",
                "--worker",
                database
            ],
            timeout=900
        )

        assert process.returncode == -signal.SIGKILL

        print("PASS: process terminated after recovery")

        store = SwarmCheckpointStore(database)

        checkpoint = store.load(MISSION_ID)

        assert (
            checkpoint["state"]["checkpoint_boundary"]
            == "RECOVERY_COMPLETED"
        )

        print("PASS: durable recovery checkpoint available")

        try:
            prepare_resume(MISSION_ID, database)
        except PermissionError:
            print("PASS: unauthorized continuation blocked")
        else:
            raise AssertionError("Approval bypassed")

        mission, progress, review = prepare_resume(
            MISSION_ID,
            database,
            approve=lambda report: True
        )

        assert review["failed_drones"] == [6]
        assert review["isolated_drones"] == [6]

        print("PASS: failed drone isolation restored")

        assert review["recovery_verified"]

        print("PASS: recovery approval validated")

        state = mission.engine.sim.states[6]

        position = (
            state.north,
            state.east,
            state.altitude
        )

        assert mission.stationary()
        assert not mission.executor.priority_routes

        print("PASS: restored swarm stationary")
        print("PASS: obsolete routes discarded")

        previous_cycles = len(progress.cycles)

        report = mission.resume(progress)

        assert report["mission_status"] == "COMPLETED"

        print("PASS: mission resumed and completed")

        assert report["cycles_attempted"] > previous_cycles
        assert report["completed_tasks"] > 0

        print("PASS: exploration continued after crash")

        state = mission.engine.sim.states[6]

        assert position == (
            state.north,
            state.east,
            state.altitude
        )

        print("PASS: failed drone remained stationary")

        assert report["minimum_separation_m"] >= 5.0

        print("PASS: collision separation maintained")

        assert report["healthy_landing_verified"]

        print("PASS: healthy drones landed safely")

        latest = store.load(MISSION_ID)

        assert (
            latest["state"]["checkpoint_boundary"]
            == "MISSION_FINISHED"
        )

        assert latest["revision"] > checkpoint["revision"]

        print("PASS: final durable checkpoint verified")

        print("\nFINAL COMBINED RECOVERY REPORT")

        for key in (
            "mission_status",
            "cycles_attempted",
            "cycles_completed",
            "completed_tasks",
            "coverage_gain_cells",
            "total_distance_m",
            "minimum_separation_m",
            "isolated_drones",
            "healthy_landing_verified"
        ):
            print(f"{key}: {report[key]}")

        print("\nALL 13 COMBINED FAILURE-CRASH TESTS PASSED")


if __name__ == "__main__":

    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        main()
