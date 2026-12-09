import numpy as np


class OccupancyGrid:

    def __init__(
        self,
        width=200,
        height=200,
        resolution=1.0,
        origin_north=-50,
        origin_east=-50
    ):

        self.width = width
        self.height = height
        self.resolution = resolution

        self.origin_north = origin_north
        self.origin_east = origin_east

        self.rows = int(height / resolution)
        self.cols = int(width / resolution)

        self.log_odds = np.zeros(
            (self.rows, self.cols),
            dtype=np.float64
        )

        self.observation_count = np.zeros(
            (self.rows, self.cols),
            dtype=np.int32
        )

        self.contributions = {}

    def world_to_grid(self, north, east):

        row = int(np.floor(
            (north - self.origin_north)
            / self.resolution
        ))

        col = int(np.floor(
            (east - self.origin_east)
            / self.resolution
        ))

        if not (
            0 <= row < self.rows
            and 0 <= col < self.cols
        ):
            return None

        return row, col

    def update(
        self, drone_id, north, east,
        occupied, confidence=0.8
    ):

        if not 0.5 < confidence < 1.0:
            raise ValueError("Invalid confidence")

        cell = self.world_to_grid(north, east)

        if cell is None:
            return False

        row, col = cell

        probability = (
            confidence if occupied
            else 1 - confidence
        )

        evidence = np.log(
            probability / (1 - probability)
        )

        self.log_odds[row, col] = np.clip(
            self.log_odds[row, col] + evidence,
            -5.0,
            5.0
        )

        self.observation_count[row, col] += 1

        self.contributions[drone_id] = (
            self.contributions.get(drone_id, 0) + 1
        )

        return True

    def get_probability_map(self):

        return 1 / (
            1 + np.exp(-self.log_odds)
        )

    def get_probability(self, north, east):

        cell = self.world_to_grid(north, east)

        if cell is None:
            return None

        row, col = cell

        return float(
            1 / (1 + np.exp(
                -self.log_odds[row, col]
            ))
        )

    def get_statistics(self):

        probabilities = self.get_probability_map()

        occupied = int(
            np.sum(probabilities >= 0.7)
        )

        free = int(
            np.sum(probabilities <= 0.3)
        )

        total = self.rows * self.cols

        observed = int(
            np.count_nonzero(
                self.observation_count
            )
        )

        return {
            "total_cells": total,
            "occupied_cells": occupied,
            "free_cells": free,
            "uncertain_cells": (
                total - occupied - free
            ),
            "observed_cells": observed,
            "coverage_percent": (
                100 * observed / total
            ),
            "total_observations": int(
                self.observation_count.sum()
            ),
            "contributing_drones": len(
                self.contributions
            )
        }
