import numpy as np

from backend.app.exploration.astar_planner import AStarPlanner
from backend.app.exploration.clearance_validator import ClearanceValidator
from backend.app.exploration.target_ranker import TargetRanker


class SafeRoutePlanner:

    def __init__(self):

        self.planner = AStarPlanner()
        self.validator = ClearanceValidator(1.5)
        self.ranker = TargetRanker()

    def allocate(
        self, drones, targets, probabilities, grid
    ):

        safe = self.validator.build_safe_map(
            probabilities, grid
        )

        safe_probabilities = np.where(
            safe, probabilities, 1.0
        )

        bids = []
        blocked = []

        for drone in drones:

            drone_id = drone["drone_id"]

            start = grid.world_to_grid(
                drone["north"], drone["east"]
            )

            if start is None or not safe[start]:

                blocked.append(drone_id)
                continue

            rankings = self.ranker.rank(
                targets,
                probabilities,
                grid,
                drone
            )

            for target in rankings:

                goal = (
                    target["row"],
                    target["col"]
                )

                route = self.planner.plan(
                    safe_probabilities,
                    grid,
                    start,
                    goal
                )

                if route["status"] != "PATH_FOUND":
                    continue

                check = self.validator.validate(
                    route["path"], safe
                )

                if check["status"] != "CLEARANCE_PASSED":
                    continue

                distance = route["distance_m"]

                distance_score = 1/(1+distance/20)

                utility = (
                    target["utility"]
                    - 0.25/(1+target["distance_m"]/20)
                    + 0.25*distance_score
                )

                bids.append({
                    **target,
                    "path": route["path"],
                    "path_distance_m": distance,
                    "utility": utility,
                    "clearance": "PASSED"
                })

        bids.sort(
            key=lambda b: (
                -b["utility"],
                b["drone_id"],
                b["target_id"]
            )
        )

        used_drones = set()
        used_targets = set()
        assignments = []

        for bid in bids:

            d = bid["drone_id"]
            t = bid["target_id"]

            if d in used_drones or t in used_targets:
                continue

            assignments.append(bid)

            used_drones.add(d)
            used_targets.add(t)

        return {
            "assignments": assignments,
            "blocked_start_drones": blocked,
            "standby_drones": [
                d["drone_id"]
                for d in drones
                if d["drone_id"] not in used_drones
            ],
            "unassigned_targets": [
                t["target_id"]
                for t in targets
                if t["target_id"] not in used_targets
            ],
            "valid_bids": len(bids),
            "total_distance_m": sum(
                a["path_distance_m"]
                for a in assignments
            )
        }
