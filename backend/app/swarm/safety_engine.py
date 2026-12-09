import math

from backend.app.swarm.collision_predictor import CollisionPredictor
from backend.app.swarm.avoidance_controller import AvoidanceController
from backend.app.swarm.resolution_planner import ResolutionPlanner
from backend.app.swarm.safety_validator import SafetyValidator


class SafetyEngine:

    def __init__(self):

        self.predictor = CollisionPredictor()
        self.avoidance = AvoidanceController()
        self.resolution = ResolutionPlanner()
        self.validator = SafetyValidator()

    def evaluate(self, positions, agents, telemetry_ages):

        required = [
            "north", "east", "altitude",
            "vn", "ve", "vd"
        ]

        for drone_id in agents:

            position = positions.get(drone_id)
            age = telemetry_ages.get(drone_id, float("inf"))

            if (
                not agents[drone_id].connected
                or position is None
                or not 0 <= age <= 2.0
                or not all(
                    math.isfinite(position.get(k, float("nan")))
                    for k in required
                )
            ):
                return {
                    "status": "TELEMETRY_UNAVAILABLE",
                    "recommendations": [],
                    "drone_id": drone_id
                }

        predictions = self.predictor.predict(positions)

        decisions = self.avoidance.evaluate(
            predictions,
            agents
        )

        recommendations = []

        for decision in decisions:

            drone_id = decision["drone_id"]

            resolution = self.resolution.resolve(
                drone_id,
                positions
            )

            selected = None
            validation = None

            for candidate in resolution["options"]:

                result = self.validator.validate(
                    positions[drone_id],
                    candidate,
                    telemetry_ages[drone_id]
                )

                if result["approved"]:
                    selected = candidate
                    validation = result
                    break

            recommendations.append({
                "drone_id": drone_id,
                "action": (
                    selected["action"]
                    if selected else "UNRESOLVED"
                ),
                "candidate": selected,
                "validation": validation,
                "status": (
                    "VALIDATED_CANDIDATE"
                    if selected else "NO_SAFE_CANDIDATE"
                )
            })

        return {
            "status": "ANALYSIS_COMPLETE",
            "predictions": predictions,
            "recommendations": recommendations
        }
