import math


class VirtualLiDAR:

    def __init__(
        self,
        environment,
        max_range=20.0,
        angular_resolution=5,
        step_size=0.25
    ):

        self.environment = environment
        self.max_range = max_range
        self.angular_resolution = angular_resolution
        self.step_size = step_size

    def scan(self, north, east):

        measurements = []

        for angle in range(
            0, 360, self.angular_resolution
        ):

            radians = math.radians(angle)

            distance = 0.0
            hit = False

            while distance < self.max_range:

                distance = min(
                    distance + self.step_size,
                    self.max_range
                )

                target_north = (
                    north + distance * math.cos(radians)
                )

                target_east = (
                    east + distance * math.sin(radians)
                )

                if self.environment.is_occupied(
                    target_north, target_east
                ):

                    hit = True
                    break

            measurements.append({
                "angle": angle,
                "distance": distance,
                "hit": hit,
                "north": target_north,
                "east": target_east
            })

        return measurements
