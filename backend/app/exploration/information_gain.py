import numpy as np

from backend.app.exploration.entropy_engine import EntropyEngine


class InformationGain:

    def __init__(self, sensor_accuracy=0.8):

        if not 0.5 < sensor_accuracy < 1.0:
            raise ValueError("Invalid sensor accuracy")

        self.accuracy = sensor_accuracy
        self.entropy = EntropyEngine()

    def calculate_gain(self, probabilities):

        p = np.asarray(probabilities, dtype=float)

        prior_entropy = self.entropy.calculate_entropy(p)

        a = self.accuracy

        positive = a*p + (1-a)*(1-p)
        negative = (1-a)*p + a*(1-p)

        posterior_positive = a*p / positive
        posterior_negative = (1-a)*p / negative

        expected_entropy = (
            positive * self.entropy.calculate_entropy(
                posterior_positive
            )
            + negative * self.entropy.calculate_entropy(
                posterior_negative
            )
        )

        return np.maximum(
            prior_entropy - expected_entropy,
            0.0
        )

    def get_gain_map(self, grid):

        return self.calculate_gain(
            grid.get_probability_map()
        )

    def estimate_region_gain(
        self, grid, north, east, radius=20.0
    ):

        probabilities = grid.get_probability_map()

        rows, cols = np.indices(probabilities.shape)

        north_coordinates = (
            grid.origin_north
            + (rows + 0.5)*grid.resolution
        )

        east_coordinates = (
            grid.origin_east
            + (cols + 0.5)*grid.resolution
        )

        mask = (
            (north_coordinates-north)**2
            + (east_coordinates-east)**2
            <= radius**2
        )

        gain = self.calculate_gain(
            probabilities[mask]
        )

        return {
            "north": float(north),
            "east": float(east),
            "estimated_gain_bits": float(gain.sum()),
            "cells_in_range": int(mask.sum())
        }
