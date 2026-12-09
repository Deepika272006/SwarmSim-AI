from backend.app.mission.mission_planner import MissionPlanner


class MissionCoordinator:

    def __init__(self):

        self.planner = MissionPlanner()
        self.planner.generate_regions()

        self.missions = {}

    def generate_missions(self):

        for drone_id in range(1, 11):

            region_id = f"REGION_{drone_id:02d}"

            altitude = 10.0 + (drone_id - 1) * 3.0

            waypoints = self.planner.generate_waypoints(
                region_id
            )

            for waypoint in waypoints:
                waypoint["altitude"] = altitude

            self.missions[drone_id] = {
                "drone_id": drone_id,
                "region_id": region_id,
                "altitude": altitude,
                "waypoints": waypoints,
                "completed_waypoints": 0,
                "status": "PENDING"
            }

        return self.missions

    def update_progress(self, drone_id):

        mission = self.missions[drone_id]

        if mission["completed_waypoints"] < len(
            mission["waypoints"]
        ):
            mission["completed_waypoints"] += 1

        if mission["completed_waypoints"] == len(
            mission["waypoints"]
        ):
            mission["status"] = "COMPLETED"
        else:
            mission["status"] = "IN_PROGRESS"

    def get_progress(self):

        total = sum(
            len(m["waypoints"])
            for m in self.missions.values()
        )

        completed = sum(
            m["completed_waypoints"]
            for m in self.missions.values()
        )

        return completed / total * 100 if total else 0
