import json
import numpy as np
from pathlib import Path

from backend.app.exploration.target_ranker import TargetRanker
from backend.app.mapping.occupancy_grid import OccupancyGrid


def main():

    grid = OccupancyGrid()
    ranker = TargetRanker()

    targets = json.loads(
        Path("data/exploration_targets.json").read_text()
    )

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    drone = {
        "drone_id": 1,
        "north": 0.0,
        "east": 0.0,
        "battery": 100.0,
        "available": True,
        "telemetry_fresh": True
    }

    print("="*60)
    print("SWARMSIM AI - INTELLIGENT TARGET RANKING")
    print("="*60)

    print("\nTEST 1: LOW BATTERY REJECTION")

    low = {**drone, "battery": 20}

    assert ranker.rank(
        targets, probabilities, grid, low
    ) == []

    print("TEST 1 PASSED")

    print("\nTEST 2: UNAVAILABLE DRONE")

    unavailable = {**drone, "available": False}

    assert ranker.rank(
        targets, probabilities, grid, unavailable
    ) == []

    print("TEST 2 PASSED")

    print("\nTEST 3: STALE TELEMETRY")

    stale = {**drone, "telemetry_fresh": False}

    assert ranker.rank(
        targets, probabilities, grid, stale
    ) == []

    print("TEST 3 PASSED")

    print("\nTEST 4: GEOFENCE FILTERING")

    rankings = ranker.rank(
        targets, probabilities, grid, drone
    )

    assert len(rankings) > 0

    assert all(
        -20 <= t["north"] <= 100
        and 0 <= t["east"] <= 150
        for t in rankings
    )

    print("Original targets:", len(targets))
    print("Eligible targets:", len(rankings))
    print("Rejected targets:", len(targets)-len(rankings))

    print("TEST 4 PASSED")

    print("\nTEST 5: UTILITY ORDERING")

    scores = [t["utility"] for t in rankings]

    assert scores == sorted(scores, reverse=True)
    assert all(0 <= s <= 1 for s in scores)

    print("TEST 5 PASSED")

    print("\nTEST 6: OCCUPIED TARGET REJECTION")

    modified = probabilities.copy()

    best = rankings[0]

    modified[best["row"], best["col"]] = 0.95

    result = ranker.rank(
        targets, modified, grid, drone
    )

    assert all(
        t["target_id"] != best["target_id"]
        for t in result
    )

    print("TEST 6 PASSED")

    print("\nRANKED EXPLORATION TARGETS")

    for i, target in enumerate(rankings, 1):

        print(
            f"Rank {i:02d} | "
            f"Target {target['target_id']:02d} | "
            f"Gain: {target['information_gain_bits']:.2f} bits | "
            f"Distance: {target['distance_m']:.2f} m | "
            f"Utility: {target['utility']:.4f}"
        )

    print("\nBEST TARGET")
    print(json.dumps(rankings[0], indent=2))

    Path("data/ranked_exploration_targets.json").write_text(
        json.dumps(rankings, indent=2)
    )

    print("\nALL TARGET RANKING TESTS PASSED")


if __name__ == "__main__":
    main()
