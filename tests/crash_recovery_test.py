import os
import sys
import signal
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.storage.checkpoint_store import CheckpointStore
from backend.app.mission.mission_coordinator import MissionCoordinator
from backend.app.mission.recoverable_mission import RecoverableMissionTracker


MISSION_ID = "CRASH_RECOVERY_TEST"
REGION_ID = "REGION_02"


def new_tracker():

    coordinator = MissionCoordinator()

    return RecoverableMissionTracker(
        coordinator.generate_missions()
    )


def writer(database):

    store = CheckpointStore(database)
    tracker = new_tracker()

    store.save(MISSION_ID, tracker)

    print("PROCESS A STARTED", flush=True)

    for i in range(4):

        tracker.complete_waypoint(
            REGION_ID, 2, i
        )

        store.save(MISSION_ID, tracker)

        print(
            f"Waypoint {i+1}/10 committed",
            flush=True
        )

    print(
        "INJECTING APPLICATION CRASH",
        flush=True
    )

    os.kill(os.getpid(), signal.SIGKILL)


def reader(database):

    print("\nPROCESS B STARTED")

    store = CheckpointStore(database)
    tracker = new_tracker()

    assert store.restore(MISSION_ID, tracker)

    region = tracker.regions[REGION_ID]

    assert region["completed_waypoints"] == 4
    assert region["assigned_drone"] == 2

    print("Persistent checkpoint recovered")
    print("Restored progress: 4/10")
    print("Restored owner: D02")

    tracker.pause_region(REGION_ID, 2)

    tracker.transfer_region(
        REGION_ID, 2, 10
    )

    store.save(MISSION_ID, tracker)

    print("Mission transferred to D10")

    remaining = tracker.get_remaining_waypoints(
        REGION_ID, 10
    )

    assert len(remaining) == 6

    for index, waypoint in enumerate(
        remaining, start=4
    ):

        tracker.complete_waypoint(
            REGION_ID, 10, index
        )

        store.save(MISSION_ID, tracker)

        print(f"D10 completed waypoint {index+1}/10")

    state = store.load(MISSION_ID)
    region = state["regions"][REGION_ID]

    assert region["completed_waypoints"] == 10
    assert region["status"] == "COMPLETED"
    assert region["assigned_drone"] == 10
    assert len(state["events"]) == 1

    assert [
        item["waypoint"]
        for item in region["history"]
    ] == list(range(1, 11))

    print("\nMISSION RESTORED AND COMPLETED")
    print("Completed waypoints: 10/10")
    print("Duplicate completion records: 0")
    print("Recovery events: 1")


def main():

    with TemporaryDirectory() as directory:

        database = str(
            Path(directory) / "crash_test.db"
        )

        print("=" * 60, flush=True)
        print("SWARMSIM AI - CRASH RECOVERY TEST", flush=True)
        print("=" * 60, flush=True)

        result = subprocess.run([
            sys.executable,
            "-u",
            "-m",
            "tests.crash_recovery_test",
            "writer",
            database
        ])

        assert result.returncode == -signal.SIGKILL

        print("\nPROCESS A CRASH CONFIRMED", flush=True)
        print(
            f"Exit code: {result.returncode}",
            flush=True
        )

        subprocess.run([
            sys.executable,
            "-u",
            "-m",
            "tests.crash_recovery_test",
            "reader",
            database
        ], check=True)

        print("\nACTUAL PROCESS CRASH RECOVERY PASSED")


if __name__ == "__main__":

    if len(sys.argv) == 3:

        if sys.argv[1] == "writer":
            writer(sys.argv[2])

        elif sys.argv[1] == "reader":
            reader(sys.argv[2])

        else:
            raise ValueError("Unknown test mode")

    else:
        main()
