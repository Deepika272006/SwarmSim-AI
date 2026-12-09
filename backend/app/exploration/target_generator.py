import numpy as np


class TargetGenerator:

    def __init__(self, min_spacing=8.0):
        if min_spacing <= 0:
            raise ValueError("Spacing must be positive")

        self.min_spacing = min_spacing

    def generate(self, clusters, grid, max_targets=10):

        if max_targets <= 0:
            return []

        candidates = {}

        for cluster in clusters:

            for row, col in cluster["cells"]:

                candidates[(row, col)] = {
                    "cluster_id": cluster["cluster_id"],
                    "row": int(row),
                    "col": int(col),
                    "north": float(
                        grid.origin_north
                        + (row + 0.5)*grid.resolution
                    ),
                    "east": float(
                        grid.origin_east
                        + (col + 0.5)*grid.resolution
                    )
                }

        if not candidates:
            return []

        candidates = list(candidates.values())

        points = np.array([
            [c["north"], c["east"]]
            for c in candidates
        ])

        centroid = points.mean(axis=0)

        first = int(np.argmax(
            np.linalg.norm(
                points-centroid, axis=1
            )
        ))

        selected = [first]

        distances = np.linalg.norm(
            points-points[first], axis=1
        )

        while len(selected) < max_targets:

            index = int(np.argmax(distances))

            if distances[index] < self.min_spacing:
                break

            selected.append(index)

            new_distances = np.linalg.norm(
                points-points[index], axis=1
            )

            distances = np.minimum(
                distances, new_distances
            )

        return [
            {
                "target_id": i + 1,
                **candidates[index]
            }
            for i, index in enumerate(selected)
        ]
