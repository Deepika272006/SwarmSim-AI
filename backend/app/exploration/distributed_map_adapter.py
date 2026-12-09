import math
import numpy as np


class DistributedMapAdapter:

    def __init__(
        self,
        local_map,
        resolution=1.0,
        origin_north=-50.0,
        origin_east=-50.0
    ):

        if (
            not math.isfinite(resolution)
            or resolution <= 0
        ):
            raise ValueError("Invalid resolution")

        if not all(
            math.isfinite(value)
            for value in (
                origin_north,
                origin_east
            )
        ):
            raise ValueError("Invalid map origin")

        self.local_map = local_map

        self.resolution = resolution

        self.origin_north = origin_north
        self.origin_east = origin_east

        self.rows = local_map.height
        self.cols = local_map.width

        self.height = self.rows * resolution
        self.width = self.cols * resolution

    def get_probability_map(self):

        probabilities = np.full(
            (self.rows, self.cols),
            0.5,
            dtype=np.float64
        )

        for row, col in self.local_map.cell_evidence:

            probabilities[row, col] = (
                self.local_map.probability(
                    row,
                    col
                )
            )

        return probabilities

    def get_observed_mask(self):

        observed = np.zeros(
            (self.rows, self.cols),
            dtype=bool
        )

        for row, col in self.local_map.cell_evidence:

            observed[row, col] = True

        return observed

    def get_unknown_mask(self):

        return ~self.get_observed_mask()

    def world_to_grid(self, north, east):

        if not all(
            math.isfinite(value)
            for value in (north, east)
        ):
            return None

        row = math.floor(
            (north - self.origin_north)
            / self.resolution
        )

        col = math.floor(
            (east - self.origin_east)
            / self.resolution
        )

        if (
            0 <= row < self.rows
            and 0 <= col < self.cols
        ):
            return row, col

        return None

    def grid_to_world(self, row, col):

        if not (
            0 <= row < self.rows
            and 0 <= col < self.cols
        ):
            raise ValueError("Cell outside map")

        return (
            self.origin_north
            + (row + 0.5) * self.resolution,
            self.origin_east
            + (col + 0.5) * self.resolution
        )

    def get_probability(self, north, east):

        cell = self.world_to_grid(
            north,
            east
        )

        if cell is None:
            return None

        return self.local_map.probability(
            *cell
        )

    def get_statistics(self):

        return self.local_map.metrics()
