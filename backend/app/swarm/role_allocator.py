import math


class RoleAllocator:

    def __init__(self, manager):

        self.manager = manager

        self.weights = {
            "battery": 0.35,
            "suitability": 0.30,
            "connectivity": 0.20,
            "availability": 0.15
        }

    def calculate_utility(self, candidate, role):

        battery = candidate["battery"] / 100

        suitability = candidate["suitability"].get(
            role, 0.0
        )

        connectivity = candidate["connectivity"]

        availability = 1 / (
            1 + candidate["workload"]
        )

        values = [
            battery,
            suitability,
            connectivity,
            availability
        ]

        if not all(
            math.isfinite(v) and 0 <= v <= 1
            for v in values
        ):
            raise ValueError("Invalid utility parameters")

        return (
            self.weights["battery"] * battery
            + self.weights["suitability"] * suitability
            + self.weights["connectivity"] * connectivity
            + self.weights["availability"] * availability
        )

    def replace_failed_role(self, failed_drone, candidates):

        role = self.manager.get_role(failed_drone)

        rankings = []

        for drone_id, candidate in candidates.items():

            if drone_id == failed_drone:
                continue

            if candidate["health"] != "HEALTHY":
                continue

            if candidate["battery"] < 30:
                continue

            if not candidate["telemetry_fresh"]:
                continue

            if self.manager.get_role(drone_id) != "RESERVE":
                continue

            score = self.calculate_utility(
                candidate, role
            )

            rankings.append({
                "drone_id": drone_id,
                "role": role,
                "score": score
            })

        rankings.sort(
            key=lambda item: (
                -item["score"],
                item["drone_id"]
            )
        )

        if not rankings:

            return {
                "status": "NO_ELIGIBLE_REPLACEMENT",
                "selected": None,
                "rankings": []
            }

        selected = rankings[0]

        self.manager.switch_role(
            selected["drone_id"],
            role,
            f"Replacing unavailable D{failed_drone:02d}"
        )

        return {
            "status": "ROLE_RECOVERED",
            "selected": selected,
            "rankings": rankings
        }

    def active_distribution(self, candidates):

        distribution = {
            role: 0
            for role in self.manager.ROLE_TARGETS
        }

        for drone_id, role in self.manager.roles.items():

            candidate = candidates.get(drone_id)

            if candidate is None:
                continue

            if candidate["health"] != "HEALTHY":
                continue

            if not candidate["telemetry_fresh"]:
                continue

            distribution[role] += 1

        return distribution
