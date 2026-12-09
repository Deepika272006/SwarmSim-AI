from backend.app.mission.mission_planner import MissionPlanner

planner = MissionPlanner()
regions = planner.generate_regions()

total_waypoints = 0

for region_id, region in regions.items():

    waypoints = planner.generate_waypoints(region_id)
    total_waypoints += len(waypoints)

    print(f"\n{region_id}")
    print(f"North: {region.north} m")
    print(f"East: {region.east} m")
    print(f"Altitude: {region.altitude} m")
    print(f"Waypoints: {len(waypoints)}")

print("\nMISSION GENERATED SUCCESSFULLY")
print("Total regions:", len(regions))
print("Total waypoints:", total_waypoints)
