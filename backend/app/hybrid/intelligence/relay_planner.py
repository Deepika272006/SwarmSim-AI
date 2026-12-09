import math


class AdaptiveRelayPlanner:

    def __init__(self, radius=15.0):
        self.radius = radius

    def graph(self, positions):

        graph = {i: set() for i in positions}
        ids = sorted(positions)

        for index, i in enumerate(ids):
            for j in ids[index+1:]:

                if math.dist(
                    positions[i], positions[j]
                ) <= self.radius:

                    graph[i].add(j)
                    graph[j].add(i)

        remaining = set(graph)
        components = []

        while remaining:

            stack = [min(remaining)]
            component = set()

            while stack:

                node = stack.pop()

                if node in component:
                    continue

                component.add(node)
                stack.extend(graph[node] - component)

            remaining -= component
            components.append(sorted(component))

        return {
            "components": components,
            "partitions": len(components),
            "links": sum(map(len, graph.values())) // 2
        }

    def plan(self, states, isolated, explorer, governor):

        healthy = {
            i: s for i, s in states.items()
            if i not in isolated
            and s.connected
            and s.armed
            and s.in_air
        }

        positions = {
            i: s.pos for i, s in healthy.items()
        }

        before = self.graph(positions)

        if before["partitions"] <= 1:
            return None

        best = None

        for i, state in sorted(healthy.items()):

            if state.backend != "lite":
                continue

            if state.battery < 30:
                continue

            for distance in (2.0, 4.0, 6.0):

                for angle in range(0, 360, 30):

                    theta = math.radians(angle)

                    target = (
                        state.pos[0] + distance * math.cos(theta),
                        state.pos[1] + distance * math.sin(theta),
                        state.pos[2]
                    )

                    if not explorer.route_clear(
                        i, state.pos, target,
                        states, governor
                    ):
                        continue

                    predicted = dict(positions)
                    predicted[i] = target

                    after = self.graph(predicted)

                    improvement = (
                        before["partitions"]
                        - after["partitions"]
                    )

                    if improvement <= 0:
                        continue

                    score = (
                        100 * improvement
                        + after["links"]
                        - 0.5 * distance
                    )

                    candidate = {
                        "drone_id": i,
                        "target": target,
                        "distance_m": distance,
                        "partitions_before": before["partitions"],
                        "predicted_partitions_after": after["partitions"],
                        "score": score
                    }

                    if best is None or score > best["score"]:
                        best = candidate

        return best
