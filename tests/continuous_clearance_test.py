import json
import numpy as np

from pathlib import Path
from types import SimpleNamespace

from backend.app.exploration.astar_planner import (
    AStarPlanner
)

p = np.load("data/continuous_occupancy_map.npy")

assert p.shape == (200, 200)
assert np.isfinite(p).all()
assert ((p >= 0) & (p <= 1)).all()

grid = SimpleNamespace(
    width=200,
    height=200,
    resolution=1.0,
    origin_north=-50.0,
    origin_east=-50.0
)

allowed = AStarPlanner().traversable_map(
    p, grid
)

blocked = np.argwhere(~allowed)

# Convert blocked cells to rectangular boundaries.
north_min = blocked[:, 0] - 50.0
north_max = north_min + 1.0

east_min = blocked[:, 1] - 50.0
east_max = east_min + 1.0

# Planned D04 horizontal segment.
start_north = 20.5
end_north = 21.5
east = 2.5

# Exact distance between this axis-aligned
# segment and each blocked cell rectangle.
dn = np.maximum(
    np.maximum(
        north_min - end_north,
        start_north - north_max
    ),
    0.0
)

de = np.maximum(
    np.maximum(
        east_min - east,
        east - east_max
    ),
    0.0
)

distances = np.hypot(dn, de)

minimum_obstacle_clearance = float(
    distances.min()
)

minimum_geofence_clearance = min(
    start_north + 20,
    100 - end_north,
    east,
    150 - east
)

minimum_clearance = min(
    minimum_obstacle_clearance,
    minimum_geofence_clearance
)

required_clearance = 1.5

approved = (
    minimum_clearance >= required_clearance
)

print("=" * 60)
print("D04 CONTINUOUS ROUTE CLEARANCE")
print("=" * 60)

print("Start: N20.5 E2.5")
print("Target: N21.5 E2.5")
print("Route length: 1.0 m")

print(
    "Blocked-cell clearance:",
    minimum_obstacle_clearance
)

print(
    "Geofence clearance:",
    minimum_geofence_clearance
)

print("Minimum clearance:", minimum_clearance)
print("Required clearance:", required_clearance)

print(
    "Clearance margin:",
    minimum_clearance - required_clearance
)

report = {
    "drone_id": 4,
    "start": [20.5, 2.5],
    "target": [21.5, 2.5],
    "route_length_m": 1.0,
    "blocked_cell_clearance_m":
        minimum_obstacle_clearance,
    "geofence_clearance_m":
        minimum_geofence_clearance,
    "minimum_clearance_m":
        minimum_clearance,
    "required_clearance_m": 1.5,
    "approved": approved,
    "status": (
        "CONTINUOUS_CLEARANCE_PASSED"
        if approved
        else "CONTINUOUS_CLEARANCE_FAILED"
    )
}

Path(
    "data/d04_continuous_clearance.json"
).write_text(json.dumps(report, indent=2))

print("STATUS:", report["status"])
print("REPORT SAVED")
print("NO FLIGHT COMMANDS EXECUTED")

assert approved, "Insufficient route clearance"
