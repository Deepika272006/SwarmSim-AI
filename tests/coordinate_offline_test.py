import math

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)
from backend.app.mission.mission_planner import (
    MissionPlanner
)

latitude = 17.0
longitude = 75.0

converter = CoordinateConverter(latitude, longitude)

# Test 1: Origin preservation
lat, lon = converter.local_to_global(0, 0)

assert math.isclose(lat, latitude, abs_tol=1e-8)
assert math.isclose(lon, longitude, abs_tol=1e-8)

print("PASS: Origin preservation")

# Test 2: Northward movement
lat, lon = converter.local_to_global(100, 0)

assert lat > latitude
assert math.isclose(lon, longitude, abs_tol=1e-8)

print("PASS: Northward movement")

# Test 3: Eastward movement
lat, lon = converter.local_to_global(0, 100)

assert lon > longitude
assert math.isclose(lat, latitude, abs_tol=1e-8)

print("PASS: Eastward movement")

# Test 4: Southward movement
lat, lon = converter.local_to_global(-100, 0)

assert lat < latitude

print("PASS: Southward movement")

# Test 5: Westward movement
lat, lon = converter.local_to_global(0, -100)

assert lon < longitude

print("PASS: Westward movement")

# Test 6: Approximate distance accuracy
lat, lon = converter.local_to_global(100, 0)

distance = (lat - latitude) * 111195

assert 98 <= distance <= 102

print("PASS: Distance accuracy")

# Test 7: Mission region conversion
planner = MissionPlanner()
planner.generate_regions()

assert planner.regions

for region_id, region in planner.regions.items():

    lat, lon = converter.local_to_global(
        region.north,
        region.east
    )

    assert math.isfinite(lat)
    assert math.isfinite(lon)
    assert -90 <= lat <= 90
    assert -180 <= lon <= 180

    print(
        f"PASS: {region_id} "
        f"Lat={lat:.8f}, Lon={lon:.8f}"
    )

print("\nALL OFFLINE COORDINATE CHECKS PASSED")
