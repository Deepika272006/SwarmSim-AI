import json
import numpy as np

from pathlib import Path

from backend.app.exploration.clearance_validator import ClearanceValidator
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    validator = ClearanceValidator(1.5)

    print("="*60)
    print("SWARMSIM AI - OBSTACLE CLEARANCE")
    print("="*60)

    print("\nTEST 1: OPEN SPACE")

    p = np.full((200, 200), 0.2)

    safe = validator.build_safe_map(p, grid)

    assert safe[80, 80]

    print("TEST 1 PASSED")

    print("\nTEST 2: OBSTACLE INFLATION")

    p[80, 80] = 0.95

    safe = validator.build_safe_map(p, grid)

    assert not safe[80, 80]
    assert not safe[80, 81]
    assert not safe[81, 80]
    assert safe[80, 83]

    print("TEST 2 PASSED")

    print("\nTEST 3: UNKNOWN SPACE CLEARANCE")

    p = np.full((200, 200), 0.2)
    p[80, 80] = 0.5

    safe = validator.build_safe_map(p, grid)

    assert not safe[80, 81]

    print("TEST 3 PASSED")

    print("\nTEST 4: GEOFENCE CLEARANCE")

    assert not safe[80, 50]
    assert safe[80, 53]

    print("TEST 4 PASSED")

    print("\nTEST 5: UNSAFE PATH REJECTION")

    result = validator.validate(
        [(80, 83), (80, 82), (80, 81)],
        safe
    )

    assert result["status"] == "CLEARANCE_FAILED"

    print("TEST 5 PASSED")

    print("\nTEST 6: SAVED EXPLORATION ROUTES")

    p = np.load(
        "data/continuous_occupancy_map.npy"
    )

    safe = validator.build_safe_map(p, grid)

    routes = json.loads(
        Path("data/exploration_routes.json").read_text()
    )

    reports = []

    for route in routes:

        result = validator.validate(
            route["path"], safe
        )

        reports.append({
            "drone_id": route["drone_id"],
            "target_id": route["target_id"],
            **result
        })

        print(
            f"D{route['drone_id']:02d} | "
            f"{result['status']} | "
            f"Unsafe cells: "
            f"{len(result['unsafe_cells'])}"
        )

    passed = sum(
        r["status"] == "CLEARANCE_PASSED"
        for r in reports
    )

    print("\nClearance passed:", passed)
    print("Clearance failed:", len(reports)-passed)
    print("Safe map cells:", int(safe.sum()))

    np.save(
        "data/clearance_safe_map.npy", safe
    )

    Path("data/clearance_report.json").write_text(
        json.dumps(reports, indent=2)
    )

    print("\nALL CLEARANCE DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
