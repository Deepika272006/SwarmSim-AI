from backend.app.exploration.target_ranker import TargetRanker


class TargetAllocator:

    def __init__(self):
        self.ranker = TargetRanker()

    def allocate(
        self, drones, targets, probabilities, grid
    ):

        bids = []

        for drone in drones:

            rankings = self.ranker.rank(
                targets,
                probabilities,
                grid,
                drone
            )

            bids.extend(rankings)

        bids.sort(
            key=lambda b: (
                -b["utility"],
                b["drone_id"],
                b["target_id"]
            )
        )

        assigned_drones = set()
        assigned_targets = set()
        assignments = []

        for bid in bids:

            drone_id = bid["drone_id"]
            target_id = bid["target_id"]

            if drone_id in assigned_drones:
                continue

            if target_id in assigned_targets:
                continue

            assignments.append(bid)

            assigned_drones.add(drone_id)
            assigned_targets.add(target_id)

        standby = [
            d["drone_id"]
            for d in drones
            if d["drone_id"] not in assigned_drones
        ]

        unassigned_targets = [
            t["target_id"]
            for t in targets
            if t["target_id"] not in assigned_targets
        ]

        return {
            "assignments": assignments,
            "standby_drones": standby,
            "unassigned_targets": unassigned_targets,
            "total_bids": len(bids),
            "total_utility": sum(
                a["utility"] for a in assignments
            )
        }
