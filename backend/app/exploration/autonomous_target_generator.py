import math
import numpy as np

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)

from backend.app.exploration.entropy_engine import (
    EntropyEngine
)

from backend.app.exploration.frontier_detector import (
    FrontierDetector
)

from backend.app.exploration.frontier_clusterer import (
    FrontierClusterer
)

from backend.app.exploration.geofence_target_generator import (
    GeofenceTargetGenerator
)

from backend.app.exploration.target_ranker import (
    TargetRanker
)


class AutonomousTargetGenerator:

    def __init__(
        self,
        min_spacing=8.0,
        min_cluster_size=3,
        max_targets=10
    ):

        if (
            not math.isfinite(min_spacing)
            or min_spacing <= 0
        ):
            raise ValueError("Invalid target spacing")

        if (
            type(min_cluster_size) is not int
            or min_cluster_size <= 0
        ):
            raise ValueError("Invalid cluster size")

        if (
            type(max_targets) is not int
            or max_targets <= 0
        ):
            raise ValueError("Invalid target limit")

        self.max_targets = max_targets

        self.entropy = EntropyEngine()

        self.detector = FrontierDetector()

        self.clusterer = FrontierClusterer(
            min_cluster_size=min_cluster_size
        )

        self.generator = GeofenceTargetGenerator(
            min_spacing=min_spacing
        )

        self.ranker = TargetRanker()

        self.stats = {
            "planning_cycles": 0,
            "generated_targets": 0,
            "successful_plans": 0,
            "empty_plans": 0,
            "ineligible_drones": 0
        }

    def detect_unexplored_frontiers(
        self,
        probabilities,
        observed
    ):

        base = self.detector.detect(
            probabilities
        )

        unknown = ~observed

        padded = np.pad(
            unknown,
            1,
            constant_values=False
        )

        adjacent_unknown = (
            padded[:-2, 1:-1]
            | padded[2:, 1:-1]
            | padded[1:-1, :-2]
            | padded[1:-1, 2:]
        )

        return (
            base
            & observed
            & adjacent_unknown
        )

    def eligible(self, drone):

        values = (
            drone["north"],
            drone["east"],
            drone["battery"]
        )

        return (
            all(math.isfinite(v) for v in values)
            and 30 <= drone["battery"] <= 100
            and drone.get("available", False)
            and drone.get("telemetry_fresh", False)
        )

    def plan(self, local_map, drone):

        if local_map.drone_id != drone["drone_id"]:

            raise ValueError(
                "Drone and local map identity mismatch"
            )

        self.stats["planning_cycles"] += 1

        if not self.eligible(drone):

            self.stats["ineligible_drones"] += 1

            return {
                "status": "DRONE_INELIGIBLE",
                "drone_id": drone["drone_id"],
                "targets": [],
                "selected_target": None
            }

        grid = DistributedMapAdapter(
            local_map
        )

        probabilities = grid.get_probability_map()

        observed = grid.get_observed_mask()

        frontier = self.detect_unexplored_frontiers(
            probabilities,
            observed
        )

        clusters = self.clusterer.cluster(
            frontier,
            grid
        )

        generated = self.generator.generate(
            clusters,
            grid,
            max_targets=self.max_targets
        )

        rankings = self.ranker.rank(
            generated["targets"],
            probabilities,
            grid,
            drone
        )

        # Target identity remains stable across
        # planning cycles and independent drones.

        for target in rankings:

            target["target_key"] = (
                f"R{target['row']:03d}"
                f"C{target['col']:03d}"
            )

        entropy_map = self.entropy.calculate_entropy(
            probabilities
        )

        self.stats["generated_targets"] += len(
            rankings
        )

        if rankings:

            status = "TARGETS_AVAILABLE"

            self.stats["successful_plans"] += 1

        else:

            status = "NO_FRONTIER_TARGETS"

            self.stats["empty_plans"] += 1

        return {
            "status": status,
            "drone_id": drone["drone_id"],
            "observations": len(
                local_map.observations
            ),
            "observed_cells": int(
                observed.sum()
            ),
            "unexplored_cells": int(
                (~observed).sum()
            ),
            "mean_entropy": float(
                entropy_map.mean()
            ),
            "frontier_cells": int(
                frontier.sum()
            ),
            "frontier_clusters": len(clusters),
            "accepted_frontier_cells":
                generated["accepted_frontier_cells"],
            "rejected_frontier_cells":
                generated["rejected_frontier_cells"],
            "generated_targets": len(rankings),
            "targets": rankings,
            "selected_target": (
                rankings[0]
                if rankings
                else None
            )
        }

    def metrics(self):

        return dict(self.stats)
