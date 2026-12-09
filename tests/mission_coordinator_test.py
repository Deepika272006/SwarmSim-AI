from backend.app.mission.mission_coordinator import MissionCoordinator

coordinator = MissionCoordinator()

missions = coordinator.generate_missions()

for drone_id, mission in missions.items():

    print(
        f"D{drone_id:02d} | "
        f"{mission['region_id']} | "
        f"Altitude: {mission['altitude']} m | "
        f"Waypoints: {len(mission['waypoints'])} | "
        f"{mission['status']}"
    )

print("\nTotal missions:", len(missions))

print(
    "Total waypoints:",
    sum(len(m["waypoints"]) for m in missions.values())
)

print("Mission progress:", coordinator.get_progress())

print("\nSWARM MISSION COORDINATOR READY")
