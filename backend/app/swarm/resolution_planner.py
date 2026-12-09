from backend.app.swarm.collision_predictor import CollisionPredictor


class ResolutionPlanner:

    def __init__(self):

        self.predictor = CollisionPredictor()
        self.minimum_separation = 5.0

        self.candidates = {
            "HOLD": (0.0, 0.0, 0.0),
            "MOVE_EAST": (0.0, 2.0, 0.0),
            "MOVE_WEST": (0.0, -2.0, 0.0),
            "CLIMB": (0.0, 0.0, -1.0),
            "DESCEND": (0.0, 0.0, 1.0)
        }

    def resolve(self, drone_id, positions):

        options = []

        for action, velocity in self.candidates.items():

            simulated = {
                key: value.copy()
                for key, value in positions.items()
            }

            simulated[drone_id]["vn"] = velocity[0]
            simulated[drone_id]["ve"] = velocity[1]
            simulated[drone_id]["vd"] = velocity[2]

            predictions = self.predictor.predict(simulated)

            relevant = [
                result for result in predictions
                if drone_id in (
                    result["drone_1"],
                    result["drone_2"]
                )
            ]

            if not relevant:
                continue

            minimum = min(
                result["predicted_distance"]
                for result in relevant
            )

            options.append({
                "action": action,
                "velocity": velocity,
                "minimum_separation": minimum
            })

        options.sort(
            key=lambda item: item["minimum_separation"],
            reverse=True
        )

        best = options[0] if options else None

        approved = (
            best is not None
            and best["minimum_separation"]
            >= self.minimum_separation
        )

        return {
            "drone_id": drone_id,
            "options": options,
            "selected": best if approved else None,
            "status": (
                "CANDIDATE_FOUND"
                if approved
                else "NO_SAFE_CANDIDATE"
            )
        }
