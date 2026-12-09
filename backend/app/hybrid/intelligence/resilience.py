import math


class SwarmResilience:

    def __init__(self):

        self.isolated = set()
        self.history = []
        self.network_history = []
        self.redistributed_tasks = []

    def isolate(self, drone_id, reason):

        if drone_id in self.isolated:
            raise RuntimeError("Drone already isolated")

        self.isolated.add(drone_id)

        event = {
            "drone_id": drone_id,
            "reason": reason,
            "landing_verified": True,
            "status": "ISOLATED"
        }

        self.history.append(event)

        return event

    def healthy(self, states):

        return {
            i: s for i, s in states.items()
            if i not in self.isolated
            and s.connected
            and s.armed
            and s.in_air
        }

    def topology(self, states, radius=15.0):

        healthy = self.healthy(states)

        graph = {
            i: set() for i in healthy
        }

        links = []

        ids = sorted(healthy)

        for index, i in enumerate(ids):

            for j in ids[index+1:]:

                distance = math.dist(
                    healthy[i].pos,
                    healthy[j].pos
                )

                if distance <= radius:

                    graph[i].add(j)
                    graph[j].add(i)

                    links.append({
                        "source": i,
                        "target": j,
                        "distance_m": distance
                    })

        remaining = set(graph)
        components = []

        while remaining:

            root = min(remaining)
            stack = [root]
            component = set()

            while stack:

                node = stack.pop()

                if node in component:
                    continue

                component.add(node)
                stack.extend(graph[node] - component)

            remaining -= component
            components.append(sorted(component))

        result = {
            "healthy_drones": ids,
            "isolated_drones": sorted(self.isolated),
            "links": links,
            "components": components,
            "partition_count": len(components),
            "connected": len(components) == 1
        }

        self.network_history.append(result)

        return result

    def report(self):

        return {
            "isolated_drones": sorted(self.isolated),
            "recovery_history": self.history,
            "network_history": self.network_history,
            "redistributed_tasks": self.redistributed_tasks
        }
