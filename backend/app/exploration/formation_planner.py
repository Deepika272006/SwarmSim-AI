import math
import numpy as np


class FormationPlanner:

    def __init__(self, min_separation=5.0):

        self.min_separation = min_separation

    def plan(self, drones, safe_map, grid):

        rows, cols = np.where(safe_map)

        points = np.column_stack((
            grid.origin_north
            + (rows+0.5)*grid.resolution,

            grid.origin_east
            + (cols+0.5)*grid.resolution
        ))

        selected = []
        rejected = []

        for drone in sorted(
            drones,
            key=lambda d: d["drone_id"]
        ):

            original = np.array([
                drone["north"],
                drone["east"]
            ])

            distances = np.linalg.norm(
                points-original, axis=1
            )

            found = False

            for index in np.argsort(
                distances, kind="stable"
            ):

                north, east = points[index]

                if any(
                    math.hypot(
                        north-p["north"],
                        east-p["east"]
                    ) < self.min_separation
                    for p in selected
                ):
                    continue

                selected.append({
                    "drone_id": drone["drone_id"],
                    "original_north": drone["north"],
                    "original_east": drone["east"],
                    "north": float(north),
                    "east": float(east),
                    "row": int(rows[index]),
                    "col": int(cols[index]),
                    "displacement_m": float(
                        distances[index]
                    )
                })

                found = True
                break

            if not found:
                rejected.append(drone["drone_id"])

        return {
            "positions": selected,
            "rejected_drones": rejected,
            "total_positions": len(selected)
        }
