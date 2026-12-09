import time


class RoleManager:

    ROLE_TARGETS = {
        "SCOUT": 3,
        "MAPPER": 2,
        "RELAY": 1,
        "RESPONDER": 2,
        "GUARDIAN": 1,
        "RESERVE": 1
    }

    def __init__(self):

        self.roles = {}
        self.events = []

    def initialize(self):

        drone_id = 1

        for role, count in self.ROLE_TARGETS.items():

            for _ in range(count):

                self.roles[drone_id] = role
                drone_id += 1

        return self.roles.copy()

    def get_role(self, drone_id):

        return self.roles.get(drone_id, "UNASSIGNED")

    def switch_role(self, drone_id, new_role, reason):

        if drone_id not in self.roles:
            raise ValueError("Unknown drone")

        if new_role not in self.ROLE_TARGETS:
            raise ValueError("Invalid role")

        old_role = self.roles[drone_id]

        if old_role == new_role:
            return False

        self.roles[drone_id] = new_role

        self.events.append({
            "drone_id": drone_id,
            "old_role": old_role,
            "new_role": new_role,
            "reason": reason,
            "timestamp": time.time()
        })

        return True

    def get_distribution(self):

        distribution = {
            role: 0 for role in self.ROLE_TARGETS
        }

        for role in self.roles.values():
            distribution[role] += 1

        return distribution
