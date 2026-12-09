import math
import time

from itertools import combinations


class MissionSupervisor:

    def __init__(
        self,
        converter,
        reference_altitude
    ):

        self.converter = converter
        self.reference_altitude = reference_altitude

        self.expected_drone_ids = set(range(1, 11))
        self.max_telemetry_age = 2.0
        self.minimum_separation = 5.0
        self.warning_separation = 6.0

        self.minimum_observed = float("inf")
        self.last_result = None
        self.aborted = False

    def evaluate(self, agents, active_drone=4):

        reasons = []
        positions = {}
        now = time.monotonic()

        if set(agents) != self.expected_drone_ids:
            reasons.append("Incomplete swarm")

        for drone_id, agent in agents.items():

            if not agent.connected:
                reasons.append(
                    f"D{drone_id:02d} disconnected"
                )
                continue

            position_age = agent.heartbeat_age()

            velocity_age = (
                now - agent.last_velocity_update
                if agent.last_velocity_update > 0
                else float("inf")
            )

            if not (
                0 <= position_age <= self.max_telemetry_age
                and 0 <= velocity_age <= self.max_telemetry_age
            ):
                reasons.append(
                    f"D{drone_id:02d} stale telemetry"
                )
                continue

            values = [
                agent.latitude,
                agent.longitude,
                agent.absolute_altitude,
                agent.velocity_north,
                agent.velocity_east,
                agent.velocity_down
            ]

            if not all(math.isfinite(v) for v in values):
                reasons.append(
                    f"D{drone_id:02d} invalid telemetry"
                )
                continue

            north, east = self.converter.global_to_local(
                agent.latitude,
                agent.longitude
            )

            altitude = (
                agent.absolute_altitude
                - self.reference_altitude
            )

            positions[drone_id] = (
                north, east, altitude
            )

            if not (
                -20 <= north <= 100
                and 0 <= east <= 150
            ):
                reasons.append(
                    f"D{drone_id:02d} geofence violation"
                )

            if altitude > 50:
                reasons.append(
                    f"D{drone_id:02d} altitude violation"
                )

            if drone_id != active_drone:
                if agent.armed or agent.in_air:
                    reasons.append(
                        f"D{drone_id:02d} unexpected activation"
                    )

        distances = []

        for a, b in combinations(positions, 2):

            distance = math.dist(
                positions[a],
                positions[b]
            )

            distances.append(distance)

            if distance < self.warning_separation:
                reasons.append(
                    f"D{a:02d}/D{b:02d} "
                    f"separation warning: {distance:.2f} m"
                )

        minimum = min(distances) if distances else None

        if minimum is not None:
            self.minimum_observed = min(
                self.minimum_observed,
                minimum
            )

        if reasons:
            self.aborted = True

        self.last_result = {
            "approved": not self.aborted,
            "reasons": reasons,
            "minimum_separation_m": minimum,
            "validated_pairs": len(distances),
            "abort_latched": self.aborted
        }

        return self.last_result

    def is_safe(self, agents, active_drone=4):

        return self.evaluate(
            agents,
            active_drone
        )["approved"]
