import math
import networkx as nx


class MeshNetwork:

    def __init__(self, communication_range=15.0):

        if not math.isfinite(communication_range):
            raise ValueError("Invalid communication range")

        if communication_range <= 0:
            raise ValueError("Range must be positive")

        self.communication_range = communication_range
        self.graph = nx.Graph()

    def update(self, states):

        graph = nx.Graph()

        for drone_id, state in states.items():

            if state.failed:
                continue

            position = (
                state.north,
                state.east,
                state.altitude
            )

            if not all(
                math.isfinite(v) for v in position
            ):
                continue

            graph.add_node(
                drone_id,
                position=position,
                battery=state.battery
            )

        nodes = list(graph.nodes)

        for i, first in enumerate(nodes):

            for second in nodes[i + 1:]:

                distance = math.dist(
                    graph.nodes[first]["position"],
                    graph.nodes[second]["position"]
                )

                if distance <= self.communication_range:

                    quality = 1.0 / (
                        1.0 + (
                            distance /
                            self.communication_range
                        ) ** 2
                    )

                    graph.add_edge(
                        first,
                        second,
                        distance=distance,
                        quality=quality,
                        cost=1.0 / quality
                    )

        self.graph = graph

        return self.metrics()

    def neighbours(self, drone_id):

        if drone_id not in self.graph:
            return []

        return sorted(
            self.graph.neighbors(drone_id)
        )

    def route(self, source, destination):

        if source not in self.graph:
            return None

        if destination not in self.graph:
            return None

        try:

            path = nx.shortest_path(
                self.graph,
                source=source,
                target=destination,
                weight="cost"
            )

        except nx.NetworkXNoPath:

            return None

        cost = sum(
            self.graph[a][b]["cost"]
            for a, b in zip(path, path[1:])
        )

        return {
            "source": source,
            "destination": destination,
            "path": path,
            "hops": len(path) - 1,
            "cost": cost
        }

    def partitions(self):

        return sorted(
            [
                sorted(component)
                for component in
                nx.connected_components(self.graph)
            ],
            key=lambda group: (-len(group), group)
        )

    def critical_relays(self):

        return sorted(
            nx.articulation_points(self.graph)
        )

    def metrics(self):

        count = self.graph.number_of_nodes()
        links = self.graph.number_of_edges()

        components = self.partitions()

        largest = max(
            (len(group) for group in components),
            default=0
        )

        possible_pairs = count * (count - 1) // 2

        reachable_pairs = sum(
            len(group) * (len(group) - 1) // 2
            for group in components
        )

        return {
            "online_drones": count,
            "communication_links": links,
            "connected": (
                count > 0 and len(components) == 1
            ),
            "partition_count": len(components),
            "partitions": components,
            "largest_component": largest,
            "reachable_pairs": reachable_pairs,
            "possible_pairs": possible_pairs,
            "pair_reachability_percent": (
                100 * reachable_pairs / possible_pairs
                if possible_pairs else None
            ),
            "critical_relays": self.critical_relays(),
            "average_neighbours": (
                2 * links / count if count else 0
            )
        }

    def export_topology(self):

        return {
            "nodes": [
                {
                    "drone_id": node,
                    **attributes
                }
                for node, attributes in
                self.graph.nodes(data=True)
            ],
            "links": [
                {
                    "source": source,
                    "destination": destination,
                    **attributes
                }
                for source, destination, attributes
                in self.graph.edges(data=True)
            ],
            "metrics": self.metrics()
        }
