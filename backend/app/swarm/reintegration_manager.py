import time


class ReintegrationManager:

    def __init__(self):
        self.healthy_since = {}
        self.stability_time = 10.0
        self.events = []

    def rebalance(self, states, recovery):

        now = time.monotonic()

        for drone_id, state in states.items():

            if state == "HEALTHY":
                self.healthy_since.setdefault(
                    drone_id, now
                )
            else:
                self.healthy_since.pop(drone_id, None)

        for drone_id in self.healthy_since:

            if now - self.healthy_since[drone_id] < self.stability_time:
                continue

            if recovery.assignments[drone_id]:
                continue

            donors = [
                i for i in states
                if states[i] == "HEALTHY"
                and len(recovery.assignments[i]) > 1
            ]

            if not donors:
                continue

            donor = max(
                donors,
                key=lambda i: len(recovery.assignments[i])
            )

            preferred_task = f"REGION_{drone_id:02d}"

            if preferred_task in recovery.assignments[donor]:
                task = preferred_task
            else:
                task = recovery.assignments[donor][-1]

            recovery.assignments[donor].remove(task)
            recovery.assignments[drone_id].append(task)

            self.events.append({
                "restored_drone": drone_id,
                "donor_drone": donor,
                "task": task,
                "timestamp": time.time()
            })
