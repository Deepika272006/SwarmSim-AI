import time
from copy import deepcopy


class RecoverableMissionTracker:

    def __init__(self, missions):

        self.regions = {}
        self.events = []

        for drone_id, mission in missions.items():

            region_id = mission["region_id"]

            self.regions[region_id] = {
                "region_id": region_id,
                "original_drone": drone_id,
                "assigned_drone": drone_id,
                "waypoints": deepcopy(mission["waypoints"]),
                "completed_waypoints": 0,
                "status": "PENDING",
                "history": []
            }

    def get_remaining_waypoints(self, region_id, drone_id):

        region = self.regions[region_id]

        if region["assigned_drone"] != drone_id:
            raise PermissionError("Drone does not own this region")

        if region["status"] == "PAUSED":
            raise RuntimeError("Region is paused")

        start = region["completed_waypoints"]

        return deepcopy(region["waypoints"][start:])

    def complete_waypoint(self, region_id, drone_id, index):

        region = self.regions[region_id]

        if region["assigned_drone"] != drone_id:
            raise PermissionError("Invalid mission owner")

        if region["status"] == "PAUSED":
            raise RuntimeError("Region is paused")

        if index != region["completed_waypoints"]:
            raise ValueError("Unexpected waypoint index")

        if index >= len(region["waypoints"]):
            raise ValueError("Mission already completed")

        region["completed_waypoints"] += 1

        region["history"].append({
            "drone_id": drone_id,
            "waypoint": index + 1,
            "timestamp": time.time()
        })

        if region["completed_waypoints"] == len(region["waypoints"]):
            region["status"] = "COMPLETED"
        else:
            region["status"] = "IN_PROGRESS"

    def pause_region(self, region_id, drone_id):

        region = self.regions[region_id]

        if region["assigned_drone"] != drone_id:
            raise PermissionError("Invalid mission owner")

        if region["status"] == "COMPLETED":
            raise RuntimeError("Mission already completed")

        region["status"] = "PAUSED"

    def transfer_region(self, region_id, failed_drone, replacement_drone):

        region = self.regions[region_id]

        if region["assigned_drone"] != failed_drone:
            raise PermissionError("Invalid previous owner")

        if region["status"] != "PAUSED":
            raise RuntimeError("Pause region before transfer")

        if replacement_drone == failed_drone:
            raise ValueError("Replacement must be different")

        region["assigned_drone"] = replacement_drone
        region["status"] = "REASSIGNED"

        event = {
            "region": region_id,
            "failed_drone": failed_drone,
            "replacement_drone": replacement_drone,
            "completed_waypoints": region["completed_waypoints"],
            "remaining_waypoints": (
                len(region["waypoints"]) -
                region["completed_waypoints"]
            ),
            "timestamp": time.time()
        }

        self.events.append(event)

        return event

    def get_progress(self):

        total = sum(
            len(r["waypoints"])
            for r in self.regions.values()
        )

        completed = sum(
            r["completed_waypoints"]
            for r in self.regions.values()
        )

        return completed / total * 100 if total else 0
