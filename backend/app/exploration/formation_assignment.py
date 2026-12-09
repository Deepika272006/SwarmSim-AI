import numpy as np

from scipy.optimize import linear_sum_assignment


class FormationAssignment:

    def optimize(self, drones, positions):

        drones = sorted(
            drones,
            key=lambda d: d["drone_id"]
        )

        positions = sorted(
            positions,
            key=lambda p: p["drone_id"]
        )

        if len(drones) != len(positions):
            raise ValueError(
                "Drone and position counts must match"
            )

        if not drones:
            raise ValueError("Empty formation")

        starts = np.array([
            [d["north"], d["east"]]
            for d in drones
        ])

        goals = np.array([
            [p["north"], p["east"]]
            for p in positions
        ])

        if not (
            np.isfinite(starts).all()
            and np.isfinite(goals).all()
        ):
            raise ValueError("Invalid coordinates")

        cost = np.linalg.norm(
            starts[:, None, :] - goals[None, :, :],
            axis=2
        )

        rows, cols = linear_sum_assignment(cost)

        assignments = []

        for r, c in zip(rows, cols):

            drone = drones[r]
            position = positions[c]

            assignments.append({
                "drone_id": drone["drone_id"],
                "formation_slot": position["drone_id"],
                "start_north": drone["north"],
                "start_east": drone["east"],
                "goal_north": position["north"],
                "goal_east": position["east"],
                "row": position["row"],
                "col": position["col"],
                "distance_m": float(cost[r, c])
            })

        total = float(cost[rows, cols].sum())

        return {
            "assignments": assignments,
            "total_distance_m": total,
            "average_distance_m": total/len(drones),
            "maximum_distance_m": max(
                a["distance_m"]
                for a in assignments
            ),
            "reassigned_drones": sum(
                a["drone_id"] != a["formation_slot"]
                for a in assignments
            ),
            "status": "ASSIGNMENT_OPTIMIZED"
        }
