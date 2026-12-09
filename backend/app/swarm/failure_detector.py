import time


class FailureDetector:

    def __init__(self):
        self.warning_timeout = 5.0
        self.failure_timeout = 15.0
        self.confirmation_time = 5.0

        self.previous_states = {}
        self.suspected_since = {}
        self.events = []

    def evaluate(self, agent):

        drone_id = agent.drone_id
        age = agent.heartbeat_age()
        now = time.monotonic()

        if agent.last_heartbeat == 0:
            return "INITIALIZING"

        if not agent.connected or age >= self.failure_timeout:

            if drone_id not in self.suspected_since:
                self.suspected_since[drone_id] = now

            duration = now - self.suspected_since[drone_id]

            if duration >= self.confirmation_time:

                if not agent.connected:
                    return "DISCONNECTED"

                return "UNRESPONSIVE"

            return "DEGRADED"

        self.suspected_since.pop(drone_id, None)

        if age > self.warning_timeout:
            return "DEGRADED"

        return "HEALTHY"

    def scan(self, agents):

        results = {}

        for agent in agents.values():

            drone_id = agent.drone_id
            state = self.evaluate(agent)

            previous = self.previous_states.get(
                drone_id, "INITIALIZING"
            )

            if previous != state:

                self.events.append({
                    "drone_id": drone_id,
                    "previous_state": previous,
                    "new_state": state,
                    "timestamp": time.time()
                })

            self.previous_states[drone_id] = state
            results[drone_id] = state

        return results
