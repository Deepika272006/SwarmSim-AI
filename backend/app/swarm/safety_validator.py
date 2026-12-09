import math


class SafetyValidator:

    def __init__(self):

        self.min_altitude = 5.0
        self.max_altitude = 50.0

        self.min_north = -20.0
        self.max_north = 100.0

        self.min_east = -20.0
        self.max_east = 150.0

        self.max_horizontal_speed = 3.0
        self.max_vertical_speed = 1.0

        self.max_telemetry_age = 2.0
        self.minimum_separation = 5.0

    def validate(self, position, candidate, telemetry_age,
                 duration=10.0):

        reasons = []

        if candidate is None:
            return {
                "approved": False,
                "reasons": ["No safe candidate available"]
            }

        vn, ve, vd = candidate["velocity"]

        values = [
            position["north"],
            position["east"],
            position["altitude"],
            vn, ve, vd,
            telemetry_age,
            duration,
            candidate["minimum_separation"]
        ]

        if not all(math.isfinite(v) for v in values):
            return {
                "approved": False,
                "reasons": ["Invalid telemetry or candidate"]
            }

        if telemetry_age < 0 or telemetry_age > self.max_telemetry_age:
            reasons.append("Stale or invalid telemetry")

        if duration <= 0 or duration > 10.0:
            reasons.append("Invalid maneuver duration")

        if math.hypot(vn, ve) > self.max_horizontal_speed:
            reasons.append("Horizontal speed limit exceeded")

        if abs(vd) > self.max_vertical_speed:
            reasons.append("Vertical speed limit exceeded")

        if candidate["minimum_separation"] < self.minimum_separation:
            reasons.append("Insufficient predicted separation")

        target_north = position["north"] + vn * duration
        target_east = position["east"] + ve * duration
        target_altitude = position["altitude"] - vd * duration

        for north in [position["north"], target_north]:
            if not self.min_north <= north <= self.max_north:
                reasons.append("North boundary violation")
                break

        for east in [position["east"], target_east]:
            if not self.min_east <= east <= self.max_east:
                reasons.append("East boundary violation")
                break

        for altitude in [position["altitude"], target_altitude]:
            if not self.min_altitude <= altitude <= self.max_altitude:
                reasons.append("Altitude boundary violation")
                break

        return {
            "approved": len(reasons) == 0,
            "reasons": reasons,
            "target": {
                "north": target_north,
                "east": target_east,
                "altitude": target_altitude
            }
        }
