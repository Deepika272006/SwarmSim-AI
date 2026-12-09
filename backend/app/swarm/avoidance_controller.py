class AvoidanceController:

    def __init__(self):
        self.events = []

    def evaluate(self, predictions, agents):

        decisions = {}

        for result in predictions:

            id1 = result["drone_1"]
            id2 = result["drone_2"]

            if result["risk"] != "CRITICAL":
                continue

            first = agents[id1]
            second = agents[id2]

            if not first.in_air and not second.in_air:
                continue

            if not first.connected or not second.connected:
                continue

            if first.in_air and second.in_air:

                yielding_drone = max(id1, id2)
                priority_drone = min(id1, id2)

            elif first.in_air:

                yielding_drone = id1
                priority_drone = id2

            else:

                yielding_drone = id2
                priority_drone = id1

            decision = {
                "drone_id": yielding_drone,
                "priority_drone": priority_drone,
                "action": "HOLD_AND_REEVALUATE",
                "predicted_distance": result["predicted_distance"],
                "cpa_time": result["time_to_closest_approach"],
                "reason": "Predicted critical separation"
            }

            previous = decisions.get(yielding_drone)

            if previous is None or (
                decision["predicted_distance"]
                < previous["predicted_distance"]
            ):
                decisions[yielding_drone] = decision

        return list(decisions.values())
