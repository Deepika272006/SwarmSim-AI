import math
import numpy as np

from backend.app.exploration.astar_planner import AStarPlanner


class ClearanceValidator:

    def __init__(self, clearance_m=1.5):

        if not math.isfinite(clearance_m) or clearance_m < 0:
            raise ValueError("Invalid clearance")

        self.clearance_m = clearance_m
        self.planner = AStarPlanner()

    def build_safe_map(self, probabilities, grid):

        allowed = self.planner.traversable_map(
            probabilities, grid
        )

        radius = math.ceil(
            self.clearance_m/grid.resolution + 0.5
        )

        padded = np.pad(
            allowed, radius,
            constant_values=False
        )

        rows, cols = allowed.shape
        safe = allowed.copy()

        for dr in range(-radius, radius+1):

            for dc in range(-radius, radius+1):

                distance = math.hypot(
                    max(abs(dr)-0.5, 0),
                    max(abs(dc)-0.5, 0)
                ) * grid.resolution

                if distance > self.clearance_m:
                    continue

                safe &= padded[
                    radius+dr:radius+dr+rows,
                    radius+dc:radius+dc+cols
                ]

        return safe

    def validate(self, path, safe_map):

        if not path:
            return {
                "status": "EMPTY_PATH",
                "unsafe_cells": []
            }

        rows, cols = safe_map.shape
        unsafe = []

        for r, c in path:

            if not (
                0 <= r < rows
                and 0 <= c < cols
                and safe_map[r, c]
            ):
                unsafe.append([r, c])

        return {
            "status": (
                "CLEARANCE_FAILED"
                if unsafe else "CLEARANCE_PASSED"
            ),
            "unsafe_cells": unsafe
        }
