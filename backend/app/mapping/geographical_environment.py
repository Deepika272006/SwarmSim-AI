"""OpenStreetMap footprint retrieval for geographical simulation."""

import json
import math
import hashlib
import urllib.request
import urllib.parse

from pathlib import Path

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


class GeographicalEnvironmentLoader:

    ENDPOINTS = (
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
    )

    def __init__(self, latitude, longitude):

        self.latitude = float(latitude)
        self.longitude = float(longitude)

        if not (
            math.isfinite(self.latitude)
            and math.isfinite(self.longitude)
            and -85 < self.latitude < 85
            and -180 <= self.longitude <= 180
        ):
            raise ValueError("Invalid geographical origin")

        self.converter = CoordinateConverter(
            self.latitude,
            self.longitude
        )

        self.cache_dir = Path(
            "data/geographical_environments"
        )

        self.cache_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    def bounds(self):

        south, west = self.converter.local_to_global(
            -40, -20
        )

        north, east = self.converter.local_to_global(
            120, 170
        )

        if not -180 <= west < east <= 180:
            raise ValueError("Unsupported longitude boundary")

        return south, west, north, east

    def fetch_online(self, refresh=False):

        key = (
            f"v1:{self.latitude:.7f}:"
            f"{self.longitude:.7f}"
        )

        digest = hashlib.sha256(
            key.encode()
        ).hexdigest()[:20]

        cache = self.cache_dir / f"{digest}.json"

        if cache.exists() and not refresh:

            return json.loads(
                cache.read_text()
            )

        south, west, north, east = self.bounds()

        query = f"""
        [out:json][timeout:20];
        way["building"](
            {south},{west},{north},{east}
        );
        out geom;
        """

        errors = []

        for endpoint in self.ENDPOINTS:

            print("Trying:", endpoint, flush=True)

            try:

                url = endpoint + "?" + urllib.parse.urlencode({
                    "data": query
                })

                request = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "SwarmSimAI/1.0",
                        "Accept": "application/json"
                    }
                )

                with urllib.request.urlopen(
                    request,
                    timeout=35
                ) as response:

                    raw = json.loads(response.read())

                if raw.get("remark"):
                    raise RuntimeError(raw["remark"])

                if not isinstance(raw.get("elements"), list):
                    raise ValueError("Invalid Overpass response")

                print("Connected:", endpoint, flush=True)
                break

            except Exception as error:

                errors.append(f"{endpoint}: {error}")

                print("Endpoint failed:", error, flush=True)

        else:

            raise RuntimeError(
                "All Overpass endpoints failed: "
                + "; ".join(errors)
            )

        result = self.convert(raw)

        cache.write_text(
            json.dumps(result, indent=2)
        )

        return result

    def convert(self, raw):

        obstacles = []

        for element in raw["elements"]:

            geometry = element.get(
                "geometry", []
            )

            if len(geometry) < 4:
                continue

            points = [
                self.converter.global_to_local(
                    point["lat"],
                    point["lon"]
                )
                for point in geometry
            ]

            north_values = [
                p[0] for p in points
            ]

            east_values = [
                p[1] for p in points
            ]

            n_min = min(north_values)
            n_max = max(north_values)

            e_min = min(east_values)
            e_max = max(east_values)

            if (
                n_max < -20
                or n_min > 100
                or e_max < 0
                or e_min > 150
            ):
                continue

            obstacles.append({
                "name": f"OSM_{element['id']}",
                "north_min": n_min,
                "north_max": n_max,
                "east_min": e_min,
                "east_max": e_max
            })

        return {
            "source": "OpenStreetMap",
            "geometry_type": "building_bounding_boxes",
            "latitude": self.latitude,
            "longitude": self.longitude,
            "obstacle_count": len(obstacles),
            "obstacles": obstacles
        }

    def fetch(self, refresh=False):

        try:

            result = self.fetch_online(refresh)

            result["available"] = True
            result["fallback_required"] = False

            return result

        except Exception as error:

            return {
                "source": "unavailable",
                "available": False,
                "fallback_required": True,
                "latitude": self.latitude,
                "longitude": self.longitude,
                "obstacle_count": None,
                "obstacles": None,
                "reason": str(error)
            }
