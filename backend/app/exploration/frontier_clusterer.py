import numpy as np
from collections import deque


class FrontierClusterer:

    def __init__(self, min_cluster_size=3):
        self.min_cluster_size = min_cluster_size

    def cluster(self, frontier_map, grid):

        frontier = np.asarray(frontier_map, dtype=bool)

        if frontier.ndim != 2:
            raise ValueError("Expected 2D frontier map")

        rows, cols = frontier.shape
        visited = np.zeros_like(frontier)
        clusters = []

        neighbors = [
            (-1, -1), (-1, 0), (-1, 1),
            (0, -1),           (0, 1),
            (1, -1),  (1, 0),  (1, 1)
        ]

        for r, c in np.argwhere(frontier):

            if visited[r, c]:
                continue

            queue = deque([(int(r), int(c))])
            visited[r, c] = True
            cells = []

            while queue:

                row, col = queue.popleft()
                cells.append((row, col))

                for dr, dc in neighbors:

                    nr = row + dr
                    nc = col + dc

                    if (
                        0 <= nr < rows
                        and 0 <= nc < cols
                        and frontier[nr, nc]
                        and not visited[nr, nc]
                    ):
                        visited[nr, nc] = True
                        queue.append((nr, nc))

            if len(cells) < self.min_cluster_size:
                continue

            points = np.asarray(cells)

            centroid = points.mean(axis=0)

            distances = np.sum(
                (points - centroid)**2,
                axis=1
            )

            target = points[np.argmin(distances)]

            north = (
                grid.origin_north
                + (target[0] + 0.5)*grid.resolution
            )

            east = (
                grid.origin_east
                + (target[1] + 0.5)*grid.resolution
            )

            clusters.append({
                "cluster_id": len(clusters) + 1,
                "size": len(cells),
                "cells": cells,
                "target_row": int(target[0]),
                "target_col": int(target[1]),
                "north": float(north),
                "east": float(east)
            })

        return sorted(
            clusters,
            key=lambda c: c["size"],
            reverse=True
        )
