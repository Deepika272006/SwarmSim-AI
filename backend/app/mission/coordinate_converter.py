import math


class CoordinateConverter:

    EARTH_RADIUS = 6378137.0

    def __init__(self, latitude, longitude):
        self.origin_lat = latitude
        self.origin_lon = longitude

    def local_to_global(self, north, east):

        latitude = self.origin_lat + math.degrees(
            north / self.EARTH_RADIUS
        )

        longitude = self.origin_lon + math.degrees(
            east / (
                self.EARTH_RADIUS *
                math.cos(math.radians(self.origin_lat))
            )
        )

        return latitude, longitude

    def global_to_local(self, latitude, longitude):

        north = math.radians(
            latitude - self.origin_lat
        ) * self.EARTH_RADIUS

        east = math.radians(
            longitude - self.origin_lon
        ) * self.EARTH_RADIUS * math.cos(
            math.radians(self.origin_lat)
        )

        return north, east
