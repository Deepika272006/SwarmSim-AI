import sys

from backend.app.mapping.geographical_environment import (
    GeographicalEnvironmentLoader
)

print("=" * 60)
print("SWARMSIM AI - GEOGRAPHICAL ENVIRONMENT")
print("=" * 60)

locations = [
    ("Urban - Paris", 48.8566, 2.3522),
    ("Agricultural - Punjab", 30.9010, 75.7500)
]

failures = 0

for name, latitude, longitude in locations:

    print("\nLOCATION:", name)
    print("Coordinates:", latitude, longitude)

    try:

        loader = GeographicalEnvironmentLoader(
            latitude,
            longitude
        )

        result = loader.fetch()

        print("Source:", result["source"])
        print("Buildings:", result["obstacle_count"])

        for obstacle in result["obstacles"][:5]:
            print(obstacle)

        assert all(
            o["north_min"] <= o["north_max"]
            and o["east_min"] <= o["east_max"]
            for o in result["obstacles"]
        )

        print("PASS: Geographical footprint retrieval")

    except Exception as error:

        failures += 1
        print("FAILED:", type(error).__name__, error)

print("\n" + "=" * 60)

if failures:
    print("Geographical retrieval failures:", failures)
    sys.exit(1)

print("ALL GEOGRAPHICAL RETRIEVAL TESTS PASSED")
