import math


class ReplacementSelector:

    def __init__(self):

        self.weights = {
            "battery": 0.35,
            "distance": 0.30,
            "workload": 0.25,
            "availability": 0.10
        }

    def select(self, failed_drone, target, candidates):

        rankings = []

        for drone_id, drone in candidates.items():

            if drone_id == failed_drone:
                continue

            if drone["health"] != "HEALTHY":
                continue

            if not drone["available"]:
                continue

            if drone["battery"] < 30:
                continue

            if not drone["telemetry_fresh"]:
                continue

            distance = math.hypot(
                target["north"] - drone["north"],
                target["east"] - drone["east"]
            )

            battery_score = drone["battery"] / 100
            distance_score = 1 / (1 + distance / 50)
            workload_score = 1 / (1 + drone["workload"])
            availability_score = 1.0

            score = (
                self.weights["battery"] * battery_score +
                self.weights["distance"] * distance_score +
                self.weights["workload"] * workload_score +
                self.weights["availability"] * availability_score
            )

            rankings.append({
                "drone_id": drone_id,
                "score": score,
                "battery": drone["battery"],
                "distance": distance,
                "workload": drone["workload"]
            })

        rankings.sort(
            key=lambda item: (-item["score"], item["drone_id"])
        )

        return {
            "selected": rankings[0] if rankings else None,
            "rankings": rankings,
            "status": "REPLACEMENT_FOUND" if rankings
                      else "NO_ELIGIBLE_REPLACEMENT"
        }
