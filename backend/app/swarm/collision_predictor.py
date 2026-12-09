import numpy as np
from itertools import combinations


class CollisionPredictor:

    def __init__(self):

        self.prediction_horizon = 10.0
        self.warning_distance = 5.0
        self.critical_distance = 2.0

    def predict(self, positions):

        results = []

        for id1, id2 in combinations(positions, 2):

            p1 = positions[id1]
            p2 = positions[id2]

            r = np.array([
                p2["north"] - p1["north"],
                p2["east"] - p1["east"],
                p2["altitude"] - p1["altitude"]
            ])

            v = np.array([
                p2["vn"] - p1["vn"],
                p2["ve"] - p1["ve"],
                p1["vd"] - p2["vd"]
            ])

            current_distance = float(
                np.linalg.norm(r)
            )

            speed_squared = float(np.dot(v, v))

            if speed_squared < 1e-6:

                t_cpa = 0.0

            else:

                t_cpa = float(
                    -np.dot(r, v) / speed_squared
                )

                t_cpa = max(
                    0.0,
                    min(t_cpa, self.prediction_horizon)
                )

            predicted_distance = float(
                np.linalg.norm(r + v * t_cpa)
            )

            if predicted_distance < self.critical_distance:

                risk = "CRITICAL"

            elif predicted_distance < self.warning_distance:

                risk = "WARNING"

            else:

                risk = "SAFE"

            results.append({
                "drone_1": id1,
                "drone_2": id2,
                "current_distance": current_distance,
                "predicted_distance": predicted_distance,
                "time_to_closest_approach": t_cpa,
                "risk": risk
            })

        return sorted(
            results,
            key=lambda item: item["predicted_distance"]
        )
