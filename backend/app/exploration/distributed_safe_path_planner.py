import math
import numpy as np

from backend.app.exploration.astar_planner import (
    AStarPlanner
)

from backend.app.exploration.clearance_validator import (
    ClearanceValidator
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)


class DistributedSafePathPlanner:

    def __init__(
        self,
        clearance_m=1.5,
        max_target_shift=8.0
    ):

        if (
            not math.isfinite(clearance_m)
            or clearance_m <= 0
        ):
            raise ValueError("Invalid clearance")

        if (
            not math.isfinite(max_target_shift)
            or max_target_shift < 0
        ):
            raise ValueError("Invalid target shift")

        self.clearance_m = clearance_m
        self.max_target_shift = max_target_shift

        self.planner = AStarPlanner()

        self.validator = ClearanceValidator(
            clearance_m
        )

        self.stats = {
            "planning_requests": 0,
            "successful_routes": 0,
            "rejected_routes": 0,
            "shifted_targets": 0,
            "astar_attempts": 0
        }

    def reject(self, status, drone_id):

        self.stats["rejected_routes"] += 1

        return {
            "status": status,
            "drone_id": drone_id,
            "path": [],
            "waypoints": [],
            "distance_m": None
        }

    def plan(
        self,
        local_map,
        drone,
        target
    ):

        self.stats["planning_requests"] += 1

        drone_id = drone["drone_id"]

        if local_map.drone_id != drone_id:
            raise ValueError("Map identity mismatch")

        if target["drone_id"] != drone_id:
            raise ValueError("Target identity mismatch")

        if (
            drone.get("failed", False)
            or not drone.get("available", False)
            or not drone.get("telemetry_fresh", False)
            or not drone.get("armed", False)
        ):

            return self.reject(
                "DRONE_INELIGIBLE",
                drone_id
            )

        values = (
            drone["north"],
            drone["east"],
            drone["altitude"],
            drone["battery"],
            target["north"],
            target["east"]
        )

        if not all(
            math.isfinite(v)
            for v in values
        ):

            return self.reject(
                "INVALID_STATE",
                drone_id
            )

        if not (
            5 <= drone["altitude"] <= 50
            and 30 <= drone["battery"] <= 100
        ):

            return self.reject(
                "DRONE_INELIGIBLE",
                drone_id
            )

        grid = DistributedMapAdapter(
            local_map
        )

        probabilities = grid.get_probability_map()

        observed = grid.get_observed_mask()

        probabilities = np.where(
            observed,
            probabilities,
            1.0
        )

        safe = self.validator.build_safe_map(
            probabilities,
            grid
        )

        start = grid.world_to_grid(
            drone["north"],
            drone["east"]
        )

        requested_goal = grid.world_to_grid(
            target["north"],
            target["east"]
        )

        if start is None or not safe[start]:

            return self.reject(
                "UNSAFE_START",
                drone_id
            )

        if (
            requested_goal is None
            or not -20 <= target["north"] <= 100
            or not 0 <= target["east"] <= 150
        ):

            return self.reject(
                "INVALID_TARGET",
                drone_id
            )

        if requested_goal != (
            target["row"],
            target["col"]
        ):

            return self.reject(
                "TARGET_COORDINATE_MISMATCH",
                drone_id
            )

        if (
            not observed[requested_goal]
            or probabilities[requested_goal] > 0.3
        ):

            return self.reject(
                "TARGET_NOT_KNOWN_FREE",
                drone_id
            )

        safe_probabilities = np.where(
            safe,
            probabilities,
            1.0
        )

        candidates = []

        for row, col in np.argwhere(safe):

            row = int(row)
            col = int(col)

            north, east = grid.grid_to_world(
                row, col
            )

            shift = math.hypot(
                north - target["north"],
                east - target["east"]
            )

            if shift > self.max_target_shift:
                continue

            if (row, col) == start:
                continue

            travel = math.hypot(
                north - drone["north"],
                east - drone["east"]
            )

            candidates.append((
                shift,
                travel,
                row,
                col
            ))

        candidates.sort()

        if not candidates:

            return self.reject(
                "NO_SAFE_OBSERVATION_POSITION",
                drone_id
            )

        for shift, _, row, col in candidates:

            self.stats["astar_attempts"] += 1

            goal = (row, col)

            route = self.planner.plan(
                safe_probabilities,
                grid,
                start,
                goal
            )

            if route["status"] != "PATH_FOUND":
                continue

            check = self.validator.validate(
                route["path"],
                safe
            )

            if check["status"] != "CLEARANCE_PASSED":
                continue

            waypoints = []

            for r, c in route["path"]:

                north, east = grid.grid_to_world(
                    r, c
                )

                waypoints.append({
                    "north": north,
                    "east": east,
                    "altitude": drone["altitude"],
                    "row": r,
                    "col": c
                })

            self.stats["successful_routes"] += 1

            if shift > 1e-9:
                self.stats["shifted_targets"] += 1

            start_offset = math.hypot(
                waypoints[0]["north"] - drone["north"],
                waypoints[0]["east"] - drone["east"]
            )

            return {
                "status": "PATH_FOUND",
                "drone_id": drone_id,
                "target_key": target["target_key"],
                "requested_target": {
                    "north": target["north"],
                    "east": target["east"],
                    "row": target["row"],
                    "col": target["col"]
                },
                "observation_position": waypoints[-1],
                "target_shift_m": shift,
                "path": route["path"],
                "waypoints": waypoints,
                "distance_m": (
                    route["distance_m"] + start_offset
                ),
                "clearance_m": self.clearance_m,
                "grid_clearance": "PASSED",
                "continuous_clearance_verified": False,
                "execution_approved": False,
                "map_observations": len(
                    local_map.observations
                )
            }

        return self.reject(
            "NO_FEASIBLE_ROUTE",
            drone_id
        )

    def metrics(self):

        return dict(self.stats)
