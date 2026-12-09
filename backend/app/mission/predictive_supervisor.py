import math

from backend.app.mission.mission_supervisor import (
    MissionSupervisor
)

from backend.app.swarm.collision_predictor import (
    CollisionPredictor
)


class PredictiveSupervisor(MissionSupervisor):

    def __init__(self, converter, reference_altitude):

        super().__init__(
            converter,
            reference_altitude
        )

        self.predictor = CollisionPredictor()
        self.prediction_threshold = 6.0
        self.minimum_predicted = float("inf")

    def evaluate(self, agents, active_drone=4):

        result = super().evaluate(
            agents,
            active_drone
        )

        result["predicted_pairs"] = 0
        result["minimum_predicted_separation_m"] = None
        result["predictions"] = []

        if not result["approved"]:
            return result

        positions = {}

        for drone_id, agent in agents.items():

            north, east = self.converter.global_to_local(
                agent.latitude,
                agent.longitude
            )

            positions[drone_id] = {
                "north": north,
                "east": east,
                "altitude": (
                    agent.absolute_altitude
                    - self.reference_altitude
                ),
                "vn": agent.velocity_north,
                "ve": agent.velocity_east,
                "vd": agent.velocity_down
            }

        predictions = self.predictor.predict(positions)

        result["predictions"] = predictions
        result["predicted_pairs"] = len(predictions)

        expected_count = len(self.expected_drone_ids)
        expected_pairs = expected_count * (expected_count - 1) // 2

        if len(predictions) != expected_pairs:
            result["reasons"].append(
                "Incomplete collision prediction"
            )

        for prediction in predictions:

            distance = prediction["predicted_distance"]

            if not math.isfinite(distance):

                result["reasons"].append(
                    "Invalid collision prediction"
                )

                continue

            if distance < self.prediction_threshold:

                a = prediction["drone_1"]
                b = prediction["drone_2"]
                t = prediction["time_to_closest_approach"]

                result["reasons"].append(
                    f"D{a:02d}/D{b:02d} predicted "
                    f"separation {distance:.3f} m "
                    f"in {t:.2f} seconds"
                )

        if predictions:

            minimum = min(
                p["predicted_distance"]
                for p in predictions
            )

            if math.isfinite(minimum):

                result[
                    "minimum_predicted_separation_m"
                ] = minimum

                self.minimum_predicted = min(
                    self.minimum_predicted,
                    minimum
                )

        if result["reasons"]:
            self.aborted = True

        result["approved"] = not self.aborted
        result["abort_latched"] = self.aborted

        self.last_result = result

        return result
