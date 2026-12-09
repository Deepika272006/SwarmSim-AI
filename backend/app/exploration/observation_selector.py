import math
import numpy as np


class ObservationSelector:

    def __init__(self, min_spacing=8.0, max_shift=8.0):

        self.min_spacing = min_spacing
        self.max_shift = max_shift

    def select(self, targets, safe_map, grid):

        rows, cols = np.where(safe_map)

        points = np.column_stack((
            grid.origin_north
            + (rows+0.5)*grid.resolution,

            grid.origin_east
            + (cols+0.5)*grid.resolution
        ))

        selected = []
        rejected = []

        for target in targets:

            original = np.array([
                target["north"],
                target["east"]
            ])

            distances = np.linalg.norm(
                points-original, axis=1
            )

            found = False

            for index in np.argsort(
                distances, kind="stable"
            ):

                shift = float(distances[index])

                if shift > self.max_shift:
                    break

                north, east = points[index]

                if any(
                    math.hypot(
                        north-t["north"],
                        east-t["east"]
                    ) < self.min_spacing
                    for t in selected
                ):
                    continue

                selected.append({
                    **target,
                    "original_north": target["north"],
                    "original_east": target["east"],
                    "north": float(north),
                    "east": float(east),
                    "row": int(rows[index]),
                    "col": int(cols[index]),
                    "shift_m": shift
                })

                found = True
                break

            if not found:
                rejected.append(target["target_id"])

        return {
            "targets": selected,
            "rejected_targets": rejected,
            "total_selected": len(selected)
        }
