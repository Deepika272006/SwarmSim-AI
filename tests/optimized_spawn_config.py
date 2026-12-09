import json
import math

from pathlib import Path
from backend.app.swarm.safety_validator import SafetyValidator


def main():

    validator = SafetyValidator()

    report = json.loads(
        Path(
            "data/optimized_formation_assignment.json"
        ).read_text()
    )

    assignments = sorted(
        report["assignments"],
        key=lambda a: a["drone_id"]
    )

    assert len(assignments) == 10
    assert {a["drone_id"] for a in assignments} == set(
        range(1, 11)
    )

    print("="*60)
    print("SWARMSIM AI - OPTIMIZED GAZEBO SPAWN")
    print("="*60)

    positions = []

    for a in assignments:

        north = a["goal_north"]
        east = a["goal_east"]

        assert math.isfinite(north)
        assert math.isfinite(east)

        assert validator.min_north <= north <= validator.max_north

        assert 0 <= east <= validator.max_east

        pose = f"{east},{north},0"

        positions.append({
            "drone_id": a["drone_id"],
            "instance": a["drone_id"] - 1,
            "north": north,
            "east": east,
            "gazebo_x": east,
            "gazebo_y": north,
            "gazebo_z": 0,
            "pose": pose
        })

        print(
            f"D{a['drone_id']:02d} | "
            f"N={north:6.2f} | "
            f"E={east:6.2f} | "
            f"POSE={pose}"
        )

    distances = [
        math.hypot(
            a["north"] - b["north"],
            a["east"] - b["east"]
        )
        for i, a in enumerate(positions)
        for b in positions[i+1:]
    ]

    minimum = min(distances)

    assert len(distances) == 45
    assert minimum >= 9 - 1e-9

    result = {
        "drone_count": 10,
        "positions": positions,
        "validated_pairs": len(distances),
        "minimum_separation_m": minimum,
        "status": "SPAWN_GEOMETRY_VERIFIED"
    }

    path = Path(
        "simulation/configs/optimized_spawn.json"
    )

    path.write_text(
        json.dumps(result, indent=2)
    )

    print("\nVALIDATION RESULTS")
    print("Total drones:", len(positions))
    print("Validated pairs:", len(distances))
    print("Minimum separation:", minimum, "m")
    print("Horizontal geofence: PASSED")
    print("Coordinate conversion: PASSED")
    print("Saved:", path)
    print("\nSPAWN CONFIGURATION VERIFIED")
    print("NO SIMULATOR CHANGES MADE")


if __name__ == "__main__":
    main()
