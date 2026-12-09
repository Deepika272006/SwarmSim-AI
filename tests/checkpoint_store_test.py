from tempfile import TemporaryDirectory
from pathlib import Path

from backend.app.mission.mission_coordinator import MissionCoordinator
from backend.app.mission.recoverable_mission import RecoverableMissionTracker
from backend.app.storage.checkpoint_store import CheckpointStore


def new_tracker():

    coordinator = MissionCoordinator()

    return RecoverableMissionTracker(
        coordinator.generate_missions()
    )


def main():

    with TemporaryDirectory() as directory:

        database = str(
            Path(directory) / "test_state.db"
        )

        store = CheckpointStore(database)

        mission_id = "RECOVERY_TEST"
        region_id = "REGION_02"

        tracker = new_tracker()

        print("=" * 60)
        print("SWARMSIM AI - CHECKPOINT STORAGE TEST")
        print("=" * 60)

        print("\nPHASE 1: ORIGINAL MISSION")

        for i in range(4):

            tracker.complete_waypoint(
                region_id, 2, i
            )

            store.save(mission_id, tracker)

            print(f"Waypoint {i+1}/10 saved")

        print("\nPHASE 2: APPLICATION RESTART SIMULATION")

        del tracker
        del store

        store = CheckpointStore(database)
        tracker = new_tracker()

        assert store.restore(mission_id, tracker)

        region = tracker.regions[region_id]

        assert region["completed_waypoints"] == 4
        assert region["assigned_drone"] == 2

        print("Checkpoint restored")
        print("Completed waypoints: 4/10")
        print("Mission owner: D02")
        print("TEST 1 PASSED")

        print("\nPHASE 3: MISSION TRANSFER")

        tracker.pause_region(region_id, 2)

        tracker.transfer_region(
            region_id, 2, 10
        )

        store.save(mission_id, tracker)

        del tracker
        del store

        store = CheckpointStore(database)
        tracker = new_tracker()

        assert store.restore(mission_id, tracker)

        region = tracker.regions[region_id]

        assert region["assigned_drone"] == 10
        assert region["completed_waypoints"] == 4
        assert len(tracker.events) == 1

        print("Replacement owner restored: D10")
        print("Recovery event restored")
        print("TEST 2 PASSED")

        print("\nPHASE 4: RESUME MISSION")

        remaining = tracker.get_remaining_waypoints(
            region_id, 10
        )

        assert len(remaining) == 6

        for i, waypoint in enumerate(
            remaining, start=4
        ):

            tracker.complete_waypoint(
                region_id, 10, i
            )

            store.save(mission_id, tracker)

            print(f"D10 completed waypoint {i+1}/10")

        tracker = new_tracker()

        assert store.restore(mission_id, tracker)

        region = tracker.regions[region_id]

        assert region["status"] == "COMPLETED"
        assert region["completed_waypoints"] == 10

        assert [
            entry["waypoint"]
            for entry in region["history"]
        ] == list(range(1, 11))

        assert len(tracker.events) == 1

        print("TEST 3 PASSED")

        assert store.load("UNKNOWN_MISSION") is None

        print("TEST 4 PASSED: Missing checkpoint handling")

        print("\nFINAL CHECKPOINT SUMMARY")
        print("Completed waypoints: 10/10")
        print("Mission owner: D10")
        print("Status: COMPLETED")
        print("Recovery events: 1")
        print("Duplicate completions: 0")

        print("\nALL CHECKPOINT STORAGE TESTS PASSED")


if __name__ == "__main__":
    main()
