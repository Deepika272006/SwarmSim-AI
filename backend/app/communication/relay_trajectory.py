import math


class RelayTrajectoryValidator:

    def __init__(self, minimum_separation=5.0):

        if (
            not math.isfinite(minimum_separation)
            or minimum_separation <= 0
        ):
            raise ValueError("Invalid separation")

        self.minimum_separation = minimum_separation

    def position(self, state):

        return (
            state.north,
            state.east,
            state.altitude
        )

    def segment_distance(self, start, end, point):

        direction = [
            b - a for a, b in zip(start, end)
        ]

        relative = [
            p - a for p, a in zip(point, start)
        ]

        length_squared = sum(
            value ** 2 for value in direction
        )

        if length_squared < 1e-12:
            return math.dist(start, point), 0.0

        fraction = sum(
            a * b for a, b in zip(
                relative, direction
            )
        ) / length_squared

        fraction = max(
            0.0, min(1.0, fraction)
        )

        closest = tuple(
            a + fraction * d
            for a, d in zip(start, direction)
        )

        return math.dist(
            closest, point
        ), fraction

    def inside_geofence(self, position):

        if not all(
            math.isfinite(v) for v in position
        ):
            return False

        north, east, altitude = position

        return (
            -20 <= north <= 100
            and 0 <= east <= 150
            and 5 <= altitude <= 50
        )

    def validate(
        self,
        drone_id,
        target,
        states
    ):

        if drone_id not in states:

            return {
                "approved": False,
                "reason": "UNKNOWN_DRONE"
            }

        relay = states[drone_id]

        if relay.failed or not relay.armed:

            return {
                "approved": False,
                "reason": "RELAY_UNAVAILABLE"
            }

        start = self.position(relay)

        end = (
            target["north"],
            target["east"],
            target["altitude"]
        )

        if not self.inside_geofence(start):

            return {
                "approved": False,
                "reason": "INVALID_START"
            }

        if not self.inside_geofence(end):

            return {
                "approved": False,
                "reason": "INVALID_TARGET"
            }

        # First implementation supports
        # constant-altitude relay movement.

        if abs(start[2] - end[2]) > 1e-6:

            return {
                "approved": False,
                "reason": "ALTITUDE_CHANGE_UNSUPPORTED"
            }

        checks = []
        violations = []

        for other_id, state in states.items():

            if other_id == drone_id:
                continue

            point = self.position(state)

            if not all(
                math.isfinite(v) for v in point
            ):

                return {
                    "approved": False,
                    "reason": "INVALID_PEER_POSITION",
                    "drone_id": other_id
                }

            distance, fraction = (
                self.segment_distance(
                    start, end, point
                )
            )

            check = {
                "drone_id": other_id,
                "minimum_distance_m": distance,
                "closest_path_fraction": fraction
            }

            checks.append(check)

            if distance < self.minimum_separation:

                violations.append(check)

        minimum = min(
            (
                item["minimum_distance_m"]
                for item in checks
            ),
            default=None
        )

        return {
            "approved": not violations,
            "reason": (
                "TRAJECTORY_SAFE"
                if not violations
                else "SEPARATION_VIOLATION"
            ),
            "drone_id": drone_id,
            "start": start,
            "target": end,
            "travel_distance_m": math.dist(
                start, end
            ),
            "minimum_separation_m": minimum,
            "required_separation_m": (
                self.minimum_separation
            ),
            "checked_peers": len(checks),
            "checks": checks,
            "violations": violations
        }
