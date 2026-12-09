import math

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class MapObservation:

    observation_id: str
    source: int
    sequence: int
    row: int
    col: int
    occupied: bool
    confidence: float


class DistributedMap:

    def __init__(
        self,
        drone_id,
        width=200,
        height=200
    ):

        self.drone_id = drone_id
        self.width = width
        self.height = height

        self.sequence = 0

        self.observations = {}
        self.cell_evidence = {}

        self.duplicates = 0

    def validate(self, observation):

        if type(observation.source) is not int:
            raise ValueError("Invalid source")

        if observation.source <= 0:
            raise ValueError("Invalid source")

        if type(observation.sequence) is not int:
            raise ValueError("Invalid sequence")

        if observation.sequence <= 0:
            raise ValueError("Invalid sequence")

        expected_id = (
            f"D{observation.source:02d}:"
            f"{observation.sequence:08d}"
        )

        if observation.observation_id != expected_id:
            raise ValueError("Invalid observation ID")

        if type(observation.row) is not int:
            raise ValueError("Invalid row")

        if type(observation.col) is not int:
            raise ValueError("Invalid column")

        if not 0 <= observation.row < self.height:
            raise ValueError("Row outside map")

        if not 0 <= observation.col < self.width:
            raise ValueError("Column outside map")

        if type(observation.occupied) is not bool:
            raise ValueError("Invalid occupancy state")

        if not math.isfinite(observation.confidence):
            raise ValueError("Invalid confidence")

        if not 0.5 < observation.confidence < 1.0:
            raise ValueError("Confidence outside limits")

    def integrate(self, observation):

        self.validate(observation)

        key = observation.observation_id

        if key in self.observations:

            if self.observations[key] != observation:
                raise ValueError(
                    "Conflicting observation identity"
                )

            self.duplicates += 1

            return False

        evidence = math.log(
            observation.confidence /
            (1.0 - observation.confidence)
        )

        if not observation.occupied:

            evidence = -evidence

        cell = (
            observation.row,
            observation.col
        )

        self.cell_evidence.setdefault(
            cell, {}
        )[key] = evidence

        self.observations[key] = observation

        if observation.source == self.drone_id:

            self.sequence = max(
                self.sequence,
                observation.sequence
            )

        return True

    def observe(
        self,
        row,
        col,
        occupied,
        confidence=0.8
    ):

        sequence = self.sequence + 1

        observation = MapObservation(
            observation_id=(
                f"D{self.drone_id:02d}:"
                f"{sequence:08d}"
            ),
            source=self.drone_id,
            sequence=sequence,
            row=row,
            col=col,
            occupied=occupied,
            confidence=confidence
        )

        self.integrate(observation)

        return asdict(observation)

    def probability(self, row, col):

        evidence = self.cell_evidence.get(
            (row, col), {}
        )

        log_odds = math.fsum(
            evidence[key]
            for key in sorted(evidence)
        )

        log_odds = max(
            -20.0, min(20.0, log_odds)
        )

        return 1.0 / (
            1.0 + math.exp(-log_odds)
        )

    def known_ids(self):

        return sorted(
            self.observations
        )

    def export_missing(
        self,
        known_ids,
        limit=100
    ):

        if type(limit) is not int or limit <= 0:
            raise ValueError("Invalid batch limit")

        known = set(known_ids)

        missing = [
            key
            for key in sorted(self.observations)
            if key not in known
        ]

        return {
            "observations": [
                asdict(self.observations[key])
                for key in missing[:limit]
            ],
            "remaining": max(
                0, len(missing) - limit
            )
        }

    def merge(self, payload):

        observations = payload["observations"]

        added = 0
        duplicates = 0

        for item in observations:

            observation = MapObservation(**item)

            if self.integrate(observation):

                added += 1

            else:

                duplicates += 1

        return {
            "added": added,
            "duplicates": duplicates
        }

    def snapshot(self):

        return {
            f"{row},{col}":
                self.probability(row, col)
            for row, col in sorted(
                self.cell_evidence
            )
        }

    def metrics(self):

        occupied = 0
        free = 0
        uncertain = 0

        for row, col in self.cell_evidence:

            probability = self.probability(
                row, col
            )

            if probability >= 0.7:

                occupied += 1

            elif probability <= 0.3:

                free += 1

            else:

                uncertain += 1

        total = self.width * self.height

        observed = len(self.cell_evidence)

        return {
            "drone_id": self.drone_id,
            "unique_observations":
                len(self.observations),
            "observed_cells": observed,
            "occupied_cells": occupied,
            "free_cells": free,
            "uncertain_observed_cells": uncertain,
            "unobserved_cells": total - observed,
            "coverage_percent":
                100.0 * observed / total,
            "duplicates_rejected":
                self.duplicates
        }
