import math
import json
import numpy as np

from pathlib import Path

START = np.array([20.5, 2.5])
TARGET = np.array([21.5, 2.5])

DRONE_RADIUS = 0.4
TRACKING_MARGIN = 0.5
MIN_SEPARATION = 6.0

positions = {
    1: (8.5, 2.5),
    2: (-0.5, 2.5),
    3: (-6.5, 9.5),
    4: (20.5, 2.5),
    5: (14.5, 9.5),
    6: (20.5, 17.5),
    7: (4.5, 24.5),
    8: (5.5, 11.5),
    9: (-1.5, 17.5),
    10: (11.5, 18.5)
}

segment = TARGET - START

results = []

print("=" * 60)
print("D04 TAKEOFF AND LANDING CORRIDOR")
print("=" * 60)

for drone_id, position in positions.items():

    if drone_id == 4:
        continue

    point = np.array(position)

    t = np.clip(
        np.dot(point - START, segment)
        / np.dot(segment, segment),
        0.0,
        1.0
    )

    nearest = START + t * segment

    distance = float(
        np.linalg.norm(point - nearest)
    )

    conservative_distance = (
        distance - 2 * TRACKING_MARGIN
    )

    body_clearance = (
        conservative_distance
        - 2 * DRONE_RADIUS
    )

    approved = (
        conservative_distance >= MIN_SEPARATION
    )

    results.append({
        "drone_id": drone_id,
        "nominal_separation_m": distance,
        "conservative_separation_m":
            conservative_distance,
        "body_clearance_m": body_clearance,
        "approved": approved
    })

    print(
        f"D04/D{drone_id:02d} | "
        f"Nominal: {distance:.3f} m | "
        f"Conservative: "
        f"{conservative_distance:.3f} m | "
        f"{'SAFE' if approved else 'UNSAFE'}"
    )

route_report = json.loads(
    Path(
        "data/d04_continuous_clearance.json"
    ).read_text()
)

map_clearance = (
    route_report["minimum_clearance_m"]
    - TRACKING_MARGIN
    - DRONE_RADIUS
)

minimum = min(
    r["conservative_separation_m"]
    for r in results
)

approved = (
    route_report["approved"]
    and len(results) == 9
    and all(r["approved"] for r in results)
    and map_clearance >= 1.5
)

report = {
    "active_drone": 4,
    "planned_altitude_m": 10.0,
    "drone_radius_m": DRONE_RADIUS,
    "tracking_margin_m": TRACKING_MARGIN,
    "minimum_conservative_separation_m":
        minimum,
    "remaining_map_clearance_m":
        map_clearance,
    "validated_pairs": len(results),
    "pair_results": results,
    "approved": approved,
    "status": (
        "NOMINAL_CORRIDOR_VERIFIED"
        if approved
        else "CORRIDOR_REJECTED"
    )
}

Path(
    "data/d04_corridor_report.json"
).write_text(json.dumps(report, indent=2))

print("\nFINAL RESULTS")
print("Validated pairs:", len(results))
print("Minimum separation:", minimum)
print("Remaining map clearance:", map_clearance)
print("STATUS:", report["status"])
print("REPORT SAVED")
print("NO FLIGHT COMMANDS EXECUTED")

assert approved, "Corridor validation failed"
