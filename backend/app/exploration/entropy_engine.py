import numpy as np


class EntropyEngine:

    @staticmethod
    def calculate_entropy(probabilities):

        p = np.asarray(probabilities, dtype=float)

        if not np.all(np.isfinite(p)):
            raise ValueError("Non-finite probability")

        if np.any((p < 0) | (p > 1)):
            raise ValueError("Invalid probability")

        safe = np.clip(p, 1e-12, 1 - 1e-12)

        entropy = (
            -safe * np.log2(safe)
            -(1-safe) * np.log2(1-safe)
        )

        return np.where(
            (p == 0) | (p == 1),
            0.0,
            entropy
        )

    def get_entropy_map(self, grid):

        probabilities = grid.get_probability_map()

        return self.calculate_entropy(probabilities)

    def get_statistics(self, grid):

        entropy = self.get_entropy_map(grid)

        return {
            "total_cells": int(entropy.size),
            "total_entropy_bits": float(entropy.sum()),
            "mean_entropy": float(entropy.mean()),
            "maximum_entropy": float(entropy.max()),
            "high_uncertainty_cells": int(
                np.count_nonzero(entropy >= 0.9)
            ),
            "low_uncertainty_cells": int(
                np.count_nonzero(entropy <= 0.3)
            )
        }
