import json
import math
import numpy as np

from pathlib import Path
from itertools import combinations

from backend.app.exploration.observation_selector import ObservationSelector
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    selector = ObservationSelector()

    safe = np.load(
        "data/clearance_safe_map.npy"
    )

    original = json.loads(
        Path(
            "data/geofence_exploration_targets.json"
        ).read_text()
    )["targets"]

    print("="*60)
    print("SWARMSIM AI - SAFE OBSERVATION TARGETS")
    print("="*60)

    print("\nTEST 1: EMPTY SAFE MAP")

    empty = np.zeros_like(safe, dtype=bool)

    result = selector.select(
        original, empty, grid
    )

    assert result["total_selected"] == 0

    print("TEST 1 PASSED")

    print("\nTEST 2: SAFE TARGET GENERATION")

    result = selector.select(
        original, safe, grid
    )

    targets = result["targets"]

    assert 0 < len(targets) <= len(original)

    print("Original targets:", len(original))
    print("Safe targets:", len(targets))
    print("Rejected:", result["rejected_targets"])

    print("TEST 2 PASSED")

    print("\nTEST 3: CLEARANCE VALIDATION")

    assert all(
        safe[t["row"], t["col"]]
        for t in targets
    )

    print("All selected cells satisfy clearance")
    print("TEST 3 PASSED")

    print("\nTEST 4: TARGET SEPARATION")

    distances = []

    for a, b in combinations(targets, 2):

        distance = math.hypot(
            a["north"]-b["north"],
            a["east"]-b["east"]
        )

        assert distance >= 8.0

        distances.append(distance)

    if distances:

        print(
            "Minimum separation:",
            round(min(distances), 2),
            "m"
        )

    print("TEST 4 PASSED")

    print("\nTEST 5: MAXIMUM TARGET SHIFT")

    assert all(
        0 <= t["shift_m"] <= 8.0
        for t in targets
    )

    print("TEST 5 PASSED")

    print("\nTEST 6: GEOFENCE VALIDATION")

    assert all(
        -20 <= t["north"] <= 100
        and 0 <= t["east"] <= 150
        for t in targets
    )

    print("TEST 6 PASSED")

    print("\nSAFE OBSERVATION TARGETS")

    for t in targets:

        print(
            f"T{t['target_id']:02d} | "
            f"Old: ({t['original_north']:.2f}, "
            f"{t['original_east']:.2f}) | "
            f"New: ({t['north']:.2f}, "
            f"{t['east']:.2f}) | "
            f"Shift: {t['shift_m']:.2f} m"
        )

    print(
        "\nAverage shift:",
        round(
            np.mean([t["shift_m"] for t in targets]),
            2
        ),
        "m"
    )

    Path("data/safe_observation_targets.json").write_text(
        json.dumps(result, indent=2)
    )

    print("\nALL OBSERVATION TARGET TESTS PASSED")


if __name__ == "__main__":
    main()
