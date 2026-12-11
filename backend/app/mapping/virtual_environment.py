import json
from pathlib import Path
import hashlib
import math
import random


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

    @classmethod
    def from_deployment(cls, latitude, longitude, profile="urban"):
        """Generate local, synthetic rectangular obstacles; no real map lookup."""
        latitude, longitude = float(latitude), float(longitude)
        if not (math.isfinite(latitude) and math.isfinite(longitude)
                and -90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("Invalid deployment coordinates")
        profiles = {
            "urban": (8, 7, 12, "BUILDING"),
            "rural": (4, 4, 8, "HOUSE"),
            "forest": (10, 2, 4, "TREE"),
            "coastal": (4, 5, 10, "STRUCTURE"),
            "mountain": (6, 3, 8, "ROCK"),
            "disaster": (7, 4, 10, "DEBRIS"),
        }
        profile = profile.strip().lower()
        if profile not in profiles:
            raise ValueError("Unsupported environment profile")
        key = f"v1:{latitude:.6f}:{longitude:.6f}:{profile}"
        seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big")
        rng = random.Random(seed)
        count, low, high, kind = profiles[profile]
        environment = cls()
        environment.obstacles = []
        environment.profile = profile
        environment.seed = seed
        # Keep the entire launch strip clear; separate obstacles by >= 8 m.
        for _ in range(2000):
            if len(environment.obstacles) == count:
                break
            n, e = rng.randint(35, 85), rng.randint(10, 130)
            h, w = rng.randint(low, high), rng.randint(low, high)
            if any(not (n+h+8 <= o["north_min"] or n >= o["north_max"]+8
                        or e+w+8 <= o["east_min"] or e >= o["east_max"]+8)
                   for o in environment.obstacles):
                continue
            environment.obstacles.append({
                "name": f"{kind}_{len(environment.obstacles)+1:02d}",
                "north_min": n, "north_max": n+h,
                "east_min": e, "east_max": e+w,
            })
        if len(environment.obstacles) != count:
            raise RuntimeError("Unable to generate environment")
        return environment

    @classmethod
    def from_geographical_deployment(
        cls, latitude, longitude, profile="urban"
    ):

        environment = cls.from_deployment(
            latitude, longitude, profile
        )

        environment.source = "synthetic"
        environment.geographical_available = False

        key = (
            f"v1:{float(latitude):.7f}:"
            f"{float(longitude):.7f}"
        )

        digest = hashlib.sha256(
            key.encode()
        ).hexdigest()[:20]

        cache = Path(
            "data/geographical_environments"
        ) / f"{digest}.json"

        if not cache.exists():
            return environment

        try:

            data = json.loads(cache.read_text())

            if data.get("source") != "OpenStreetMap":
                return environment

            if abs(float(data["latitude"]) - latitude) > 1e-7:
                return environment

            if abs(float(data["longitude"]) - longitude) > 1e-7:
                return environment

            obstacles = data["obstacles"]

            if not isinstance(obstacles, list):
                return environment

            for obstacle in obstacles:

                bounds = [
                    obstacle["north_min"],
                    obstacle["north_max"],
                    obstacle["east_min"],
                    obstacle["east_max"]
                ]

                if not all(math.isfinite(v) for v in bounds):
                    return environment

                if bounds[0] > bounds[1] or bounds[2] > bounds[3]:
                    return environment

                if not isinstance(obstacle["name"], str):
                    return environment

            environment.obstacles = obstacles
            environment.source = "OpenStreetMap"
            environment.geographical_available = True

        except (OSError, ValueError, KeyError, TypeError):
            return environment

        return environment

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
