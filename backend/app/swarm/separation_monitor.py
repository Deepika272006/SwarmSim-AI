import math
from itertools import combinations


class SeparationMonitor:

    def __init__(self):

        self.warning_distance = 5.0
        self.critical_distance = 2.0
        self.minimum_distance = float("inf")

    def evaluate(self, positions):

        results = []

        for id1, id2 in combinations(positions, 2):

            p1 = positions[id1]
            p2 = positions[id2]

            distance = math.sqrt(
                (p1["north"] - p2["north"]) ** 2
                + (p1["east"] - p2["east"]) ** 2
                + (p1["altitude"] - p2["altitude"]) ** 2
            )

            self.minimum_distance = min(
                self.minimum_distance,
                distance
            )

            if distance < self.critical_distance:
                status = "CRITICAL"

            elif distance < self.warning_distance:
                status = "WARNING"

            else:
                status = "SAFE"

            results.append({
                "drone_1": id1,
                "drone_2": id2,
                "distance": distance,
                "status": status
            })

        return sorted(
            results,
            key=lambda item: item["distance"]
        )
