from backend.app.mission.mission_coordinator import MissionCoordinator
from backend.app.mission.recoverable_mission import RecoverableMissionTracker

coordinator = MissionCoordinator()
missions = coordinator.generate_missions()

tracker = RecoverableMissionTracker(missions)

region_id = "REGION_02"

print("=" * 60)
print("SWARMSIM AI - MISSION RECOVERY TEST")
print("=" * 60)

print("\nD02 STARTING REGION_02")

for i in range(4):
    tracker.complete_waypoint(region_id, 2, i)
    print(f"D02 completed waypoint {i+1}/10")

print("\nSIMULATING CONTROLLED MISSION WITHDRAWAL")

tracker.pause_region(region_id, 2)

event = tracker.transfer_region(region_id, 2, 1)

print("\nRECOVERY EVENT")

for key, value in event.items():
    print(f"{key}: {value}")

remaining = tracker.get_remaining_waypoints(region_id, 1)

assert len(remaining) == 6

print("\nD01 RESUMING REGION_02")

for i, waypoint in enumerate(remaining, start=4):

    tracker.complete_waypoint(region_id, 1, i)

    print(
        f"D01 completed waypoint {i+1}/10 | "
        f"N={waypoint['north']} | E={waypoint['east']}"
    )

region = tracker.regions[region_id]

assert region["status"] == "COMPLETED"
assert region["completed_waypoints"] == 10
assert len(region["history"]) == 10
assert len(tracker.events) == 1

print("\nFINAL MISSION SUMMARY")
print(f"Region: {region_id}")
print(f"Original drone: D{region['original_drone']:02d}")
print(f"Final owner: D{region['assigned_drone']:02d}")
print(f"Completed: {region['completed_waypoints']}/10")
print(f"Status: {region['status']}")
print(f"Recovery events: {len(tracker.events)}")
print(f"Overall swarm progress: {tracker.get_progress():.1f}%")

print("\nWAYPOINT EXECUTION HISTORY")

for entry in region["history"]:
    print(
        f"Waypoint {entry['waypoint']:02d} "
        f"completed by D{entry['drone_id']:02d}"
    )

print("\nMISSION RECOVERY TEST PASSED")
