import heapq
import math
import numpy as np


class AStarPlanner:

    def __init__(self, free_threshold=0.3):
        self.free_threshold = free_threshold

    def traversable_map(self, probabilities, grid):

        p = np.asarray(probabilities, dtype=float)

        if p.ndim != 2:
            raise ValueError("Expected 2D map")

        if not np.all(np.isfinite(p)):
            raise ValueError("Invalid map")

        if np.any((p < 0) | (p > 1)):
            raise ValueError("Invalid probabilities")

        rows, cols = np.indices(p.shape)

        north = grid.origin_north + (
            rows + 0.5
        ) * grid.resolution

        east = grid.origin_east + (
            cols + 0.5
        ) * grid.resolution

        return (
            (p <= self.free_threshold)
            & (north >= -20)
            & (north <= 100)
            & (east >= 0)
            & (east <= 150)
        )

    def plan(self, probabilities, grid, start, goal):

        allowed = self.traversable_map(
            probabilities, grid
        )

        rows, cols = allowed.shape

        def valid(cell):
            r, c = cell
            return (
                0 <= r < rows
                and 0 <= c < cols
                and allowed[r, c]
            )

        start = tuple(start)
        goal = tuple(goal)

        if not valid(start) or not valid(goal):
            return {
                "status": "INVALID_ENDPOINT",
                "path": [],
                "distance_m": None
            }

        def heuristic(cell):
            return math.hypot(
                cell[0]-goal[0],
                cell[1]-goal[1]
            )

        queue = [(heuristic(start), 0.0, start)]
        costs = {start: 0.0}
        parents = {}

        directions = [
            (-1, 0), (1, 0),
            (0, -1), (0, 1),
            (-1, -1), (-1, 1),
            (1, -1), (1, 1)
        ]

        while queue:

            _, cost, current = heapq.heappop(queue)

            if cost > costs[current]:
                continue

            if current == goal:

                path = [current]

                while current in parents:
                    current = parents[current]
                    path.append(current)

                path.reverse()

                return {
                    "status": "PATH_FOUND",
                    "path": path,
                    "distance_m": (
                        cost * grid.resolution
                    )
                }

            r, c = current

            for dr, dc in directions:

                neighbor = (r+dr, c+dc)

                if not valid(neighbor):
                    continue

                if dr and dc:

                    if not valid((r+dr, c)):
                        continue

                    if not valid((r, c+dc)):
                        continue

                new_cost = cost + math.hypot(dr, dc)

                if new_cost < costs.get(
                    neighbor, float("inf")
                ):

                    costs[neighbor] = new_cost
                    parents[neighbor] = current

                    heapq.heappush(
                        queue,
                        (
                            new_cost + heuristic(neighbor),
                            new_cost,
                            neighbor
                        )
                    )

        return {
            "status": "NO_PATH",
            "path": [],
            "distance_m": None
        }
