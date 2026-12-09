import math
import numpy as np

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)


class ContinuousRouteValidator:

    def __init__(self, clearance_m=1.5):

        if (
            not math.isfinite(clearance_m)
            or clearance_m <= 0
        ):
            raise ValueError("Invalid clearance")

        self.clearance_m = clearance_m

        self.stats = {
            "validation_requests": 0,
            "approved_routes": 0,
            "rejected_routes": 0,
            "segments_checked": 0,
            "rectangles_checked": 0
        }

    @staticmethod
    def point_segment_distance(point, start, end):

        dx = end[0] - start[0]
        dy = end[1] - start[1]

        length_squared = dx*dx + dy*dy

        if length_squared == 0:

            return math.hypot(
                point[0] - start[0],
                point[1] - start[1]
            )

        t = (
            (point[0] - start[0])*dx
            + (point[1] - start[1])*dy
        ) / length_squared

        t = max(0.0, min(1.0, t))

        return math.hypot(
            point[0] - start[0] - t*dx,
            point[1] - start[1] - t*dy
        )

    @staticmethod
    def point_rectangle_distance(point, rect):

        nmin, nmax, emin, emax = rect

        dn = max(
            nmin - point[0],
            0.0,
            point[0] - nmax
        )

        de = max(
            emin - point[1],
            0.0,
            point[1] - emax
        )

        return math.hypot(dn, de)

    @staticmethod
    def intersects_rectangle(start, end, rect):

        lower = 0.0
        upper = 1.0

        for axis, minimum, maximum in (
            (0, rect[0], rect[1]),
            (1, rect[2], rect[3])
        ):

            delta = end[axis] - start[axis]

            if delta == 0:

                if not (
                    minimum <= start[axis] <= maximum
                ):
                    return False

                continue

            t1 = (
                minimum - start[axis]
            ) / delta

            t2 = (
                maximum - start[axis]
            ) / delta

            lower = max(lower, min(t1, t2))
            upper = min(upper, max(t1, t2))

            if lower > upper:
                return False

        return True

    def segment_rectangle_distance(
        self, start, end, rect
    ):

        if self.intersects_rectangle(
            start, end, rect
        ):
            return 0.0

        nmin, nmax, emin, emax = rect

        corners = (
            (nmin, emin),
            (nmin, emax),
            (nmax, emin),
            (nmax, emax)
        )

        distances = [
            self.point_rectangle_distance(
                start, rect
            ),
            self.point_rectangle_distance(
                end, rect
            )
        ]

        distances.extend(
            self.point_segment_distance(
                corner, start, end
            )
            for corner in corners
        )

        return min(distances)

    def reject(self, reason, **details):

        self.stats["rejected_routes"] += 1

        return {
            "status": "ROUTE_REJECTED",
            "reason": reason,
            "continuous_clearance_verified": False,
            "execution_approved": False,
            **details
        }

    def validate(
        self,
        local_map,
        drone,
        route,
        environment=None
    ):

        self.stats["validation_requests"] += 1

        drone_id = drone["drone_id"]

        if (
            local_map.drone_id != drone_id
            or route.get("drone_id") != drone_id
        ):

            return self.reject(
                "IDENTITY_MISMATCH"
            )

        if route.get("status") != "PATH_FOUND":

            return self.reject(
                "NO_VALID_GRID_ROUTE"
            )

        if (
            drone.get("failed", False)
            or drone.get("stabilizing", False)
            or not drone.get("available", False)
            or not drone.get("telemetry_fresh", False)
            or not drone.get("armed", False)
        ):

            return self.reject(
                "DRONE_INELIGIBLE"
            )

        values = (
            drone["north"],
            drone["east"],
            drone["altitude"],
            drone["battery"]
        )

        if not all(
            math.isfinite(v) for v in values
        ):

            return self.reject("INVALID_STATE")

        if not (
            5 <= drone["altitude"] <= 50
            and 30 <= drone["battery"] <= 100
        ):

            return self.reject(
                "DRONE_INELIGIBLE"
            )

        grid = DistributedMapAdapter(local_map)

        probabilities = grid.get_probability_map()

        observed = grid.get_observed_mask()

        unsafe = (
            ~observed
            | (probabilities > 0.3)
            | ~np.isfinite(probabilities)
        )

        waypoints = route.get("waypoints", [])
        path = route.get("path", [])

        if not waypoints or len(path) != len(waypoints):

            return self.reject(
                "INVALID_WAYPOINT_SEQUENCE"
            )

        points = [
            (drone["north"], drone["east"])
        ]

        for index, waypoint in enumerate(waypoints):

            north = waypoint["north"]
            east = waypoint["east"]
            altitude = waypoint["altitude"]

            if not all(
                math.isfinite(v)
                for v in (north, east, altitude)
            ):

                return self.reject(
                    "INVALID_WAYPOINT",
                    waypoint_index=index
                )

            if abs(
                altitude - drone["altitude"]
            ) > 1e-9:

                return self.reject(
                    "ALTITUDE_MISMATCH",
                    waypoint_index=index
                )

            cell = grid.world_to_grid(north, east)

            if (
                cell is None
                or cell != tuple(path[index])
                or cell != (
                    waypoint["row"],
                    waypoint["col"]
                )
            ):

                return self.reject(
                    "WAYPOINT_COORDINATE_MISMATCH",
                    waypoint_index=index
                )

            center = grid.grid_to_world(*cell)

            if math.hypot(
                north-center[0],
                east-center[1]
            ) > 1e-9:

                return self.reject(
                    "WAYPOINT_NOT_CELL_CENTER"
                )

            points.append((north, east))

        # Keep the entire clearance envelope
        # inside the geofence and map.

        north_min = max(
            -20.0, grid.origin_north
        )

        north_max = min(
            100.0,
            grid.origin_north + grid.height
        )

        east_min = max(
            0.0, grid.origin_east
        )

        east_max = min(
            150.0,
            grid.origin_east + grid.width
        )

        minimum = float("inf")

        for north, east in points:

            boundary_clearance = min(
                north - north_min,
                north_max - north,
                east - east_min,
                east_max - east
            )

            if boundary_clearance < self.clearance_m:

                return self.reject(
                    "GEOFENCE_CLEARANCE_FAILED"
                )

            minimum = min(
                minimum,
                boundary_clearance
            )

        # Examine all unsafe cells that could
        # lie within the required clearance.

        resolution = grid.resolution

        for index, (start, end) in enumerate(
            zip(points, points[1:])
        ):

            self.stats["segments_checked"] += 1

            margin = self.clearance_m

            rmin = max(
                0,
                math.floor(
                    (
                        min(start[0], end[0])
                        - margin
                        - grid.origin_north
                    ) / resolution
                ) - 1
            )

            rmax = min(
                grid.rows-1,
                math.floor(
                    (
                        max(start[0], end[0])
                        + margin
                        - grid.origin_north
                    ) / resolution
                ) + 1
            )

            cmin = max(
                0,
                math.floor(
                    (
                        min(start[1], end[1])
                        - margin
                        - grid.origin_east
                    ) / resolution
                ) - 1
            )

            cmax = min(
                grid.cols-1,
                math.floor(
                    (
                        max(start[1], end[1])
                        + margin
                        - grid.origin_east
                    ) / resolution
                ) + 1
            )

            for row in range(rmin, rmax+1):

                for col in range(cmin, cmax+1):

                    if not unsafe[row, col]:
                        continue

                    n = (
                        grid.origin_north
                        + row*resolution
                    )

                    e = (
                        grid.origin_east
                        + col*resolution
                    )

                    rect = (
                        n,
                        n+resolution,
                        e,
                        e+resolution
                    )

                    distance = (
                        self.segment_rectangle_distance(
                            start, end, rect
                        )
                    )

                    self.stats[
                        "rectangles_checked"
                    ] += 1

                    minimum = min(
                        minimum, distance
                    )

                    if distance < self.clearance_m:

                        return self.reject(
                            "UNSAFE_CELL_CLEARANCE",
                            segment_index=index,
                            unsafe_cell=[row, col],
                            distance_m=distance
                        )

            # Independent simulator ground-truth
            # obstacle verification.

            if environment is not None:

                for obstacle in environment.obstacles:

                    rect = (
                        obstacle["north_min"],
                        obstacle["north_max"],
                        obstacle["east_min"],
                        obstacle["east_max"]
                    )

                    distance = (
                        self.segment_rectangle_distance(
                            start, end, rect
                        )
                    )

                    self.stats[
                        "rectangles_checked"
                    ] += 1

                    minimum = min(
                        minimum, distance
                    )

                    if distance < self.clearance_m:

                        return self.reject(
                            "ENVIRONMENT_OBSTACLE_CLEARANCE",
                            segment_index=index,
                            obstacle=obstacle["name"],
                            distance_m=distance
                        )

        self.stats["approved_routes"] += 1

        return {
            "status": "CLEARANCE_PASSED",
            "drone_id": drone_id,
            "segments_validated": len(points)-1,
            "required_clearance_m": self.clearance_m,
            "certified_clearance_lower_bound_m": min(
                minimum,
                self.clearance_m
            ),
            "map_observations": len(
                local_map.observations
            ),
            "environment_checked": (
                environment is not None
            ),
            "continuous_clearance_verified": True,
            "execution_approved": False
        }

    def metrics(self):

        return dict(self.stats)
