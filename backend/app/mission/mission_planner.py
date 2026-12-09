from dataclasses import dataclass


@dataclass
class Region:
    region_id: str
    north: float
    east: float
    width: float
    length: float
    altitude: float


class MissionPlanner:

    def __init__(self):
        self.regions = {}

    def generate_regions(self):

        for i in range(10):

            row = i // 5
            col = i % 5

            region = Region(
                region_id=f"REGION_{i+1:02d}",
                north=30.0 + row * 25.0,
                east=col * 25.0,
                width=20.0,
                length=20.0,
                altitude=10.0
            )

            self.regions[region.region_id] = region

        return self.regions

    def generate_waypoints(self, region_id):

        region = self.regions[region_id]
        waypoints = []

        for i in range(5):

            north = region.north + i * 5.0

            east_start = region.east
            east_end = region.east + region.width

            if i % 2 == 0:
                points = [east_start, east_end]
            else:
                points = [east_end, east_start]

            for east in points:

                waypoints.append({
                    "north": north,
                    "east": east,
                    "altitude": region.altitude
                })

        return waypoints
