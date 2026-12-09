import numpy as np


class FrontierDetector:

    def __init__(
        self,
        free_threshold=0.3,
        unknown_min=0.45,
        unknown_max=0.55
    ):

        self.free_threshold = free_threshold
        self.unknown_min = unknown_min
        self.unknown_max = unknown_max

    def detect(self, probabilities):

        p = np.asarray(probabilities, dtype=float)

        if p.ndim != 2:
            raise ValueError("Expected 2D map")

        if not np.all(np.isfinite(p)):
            raise ValueError("Invalid probabilities")

        if np.any((p < 0) | (p > 1)):
            raise ValueError("Invalid probabilities")

        free = p <= self.free_threshold

        unknown = (
            (p >= self.unknown_min)
            & (p <= self.unknown_max)
        )

        padded = np.pad(
            unknown, 1,
            constant_values=False
        )

        adjacent_unknown = (
            padded[:-2, 1:-1]
            | padded[2:, 1:-1]
            | padded[1:-1, :-2]
            | padded[1:-1, 2:]
        )

        frontier = free & adjacent_unknown

        return frontier

    def get_candidates(self, probabilities, grid):

        frontier = self.detect(probabilities)

        candidates = []

        for row, col in np.argwhere(frontier):

            north = (
                grid.origin_north
                + (row + 0.5)*grid.resolution
            )

            east = (
                grid.origin_east
                + (col + 0.5)*grid.resolution
            )

            candidates.append({
                "row": int(row),
                "col": int(col),
                "north": float(north),
                "east": float(east)
            })

        return candidates
