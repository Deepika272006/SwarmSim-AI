from backend.app.exploration.target_generator import TargetGenerator


class GeofenceTargetGenerator:

    def __init__(self, min_spacing=8.0):

        self.generator = TargetGenerator(
            min_spacing=min_spacing
        )

        self.north_min = -20.0
        self.north_max = 100.0
        self.east_min = 0.0
        self.east_max = 150.0

    def is_inside(self, north, east):

        return (
            self.north_min <= north <= self.north_max
            and self.east_min <= east <= self.east_max
        )

    def generate(
        self, clusters, grid, max_targets=10
    ):

        filtered = []
        accepted = 0
        rejected = 0

        for cluster in clusters:

            valid_cells = []

            for row, col in cluster["cells"]:

                north = (
                    grid.origin_north
                    + (row + 0.5)*grid.resolution
                )

                east = (
                    grid.origin_east
                    + (col + 0.5)*grid.resolution
                )

                if self.is_inside(north, east):

                    valid_cells.append((row, col))
                    accepted += 1

                else:

                    rejected += 1

            if valid_cells:

                filtered.append({
                    "cluster_id": cluster["cluster_id"],
                    "cells": valid_cells
                })

        targets = self.generator.generate(
            filtered,
            grid,
            max_targets=max_targets
        )

        return {
            "targets": targets,
            "accepted_frontier_cells": accepted,
            "rejected_frontier_cells": rejected,
            "generated_targets": len(targets)
        }
