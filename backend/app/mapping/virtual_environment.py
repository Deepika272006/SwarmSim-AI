class VirtualEnvironment:

    def __init__(self):

        self.obstacles = [
            {
                "name": "BUILDING_01",
                "north_min": 35,
                "north_max": 45,
                "east_min": 15,
                "east_max": 25
            },
            {
                "name": "BUILDING_02",
                "north_min": 60,
                "north_max": 75,
                "east_min": 40,
                "east_max": 50
            },
            {
                "name": "BUILDING_03",
                "north_min": 40,
                "north_max": 50,
                "east_min": 80,
                "east_max": 95
            }
        ]

    def is_occupied(self, north, east):

        for obstacle in self.obstacles:

            if (
                obstacle["north_min"] <= north
                <= obstacle["north_max"]
                and obstacle["east_min"] <= east
                <= obstacle["east_max"]
            ):
                return True

        return False
