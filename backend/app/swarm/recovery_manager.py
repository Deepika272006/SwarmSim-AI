import time


class RecoveryManager:

    def __init__(self):
        self.assignments = {
            i: [f"REGION_{i:02d}"]
            for i in range(1, 11)
        }

        self.recovery_events = []

    def calculate_bid(self, agent):

        workload = len(
            self.assignments[agent.drone_id]
        )

        battery_score = agent.battery / 100

        return battery_score / (1 + workload)

    def recover(self, agents, states):

        healthy = [
            agent for agent in agents.values()
            if states[agent.drone_id] == "HEALTHY"
        ]

        if not healthy:
            return []

        events = []

        for drone_id, state in states.items():

            if state not in [
                "UNRESPONSIVE",
                "DISCONNECTED"
            ]:
                continue

            while self.assignments[drone_id]:

                task = self.assignments[drone_id][0]

                winner = max(
                    healthy,
                    key=self.calculate_bid
                )

                self.assignments[drone_id].remove(task)

                self.assignments[
                    winner.drone_id
                ].append(task)

                event = {
                    "failed_drone": drone_id,
                    "replacement_drone": winner.drone_id,
                    "task": task,
                    "timestamp": time.time()
                }

                self.recovery_events.append(event)
                events.append(event)

        return events
