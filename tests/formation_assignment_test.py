import json
import numpy as np

from pathlib import Path

from backend.app.exploration.formation_assignment import FormationAssignment


def main():

    optimizer = FormationAssignment()

    print("="*60)
    print("SWARMSIM AI - OPTIMAL FORMATION ASSIGNMENT")
    print("="*60)

    print("\nTEST 1: SWAPPED POSITIONS")

    drones = [
        {"drone_id": 1, "north": 0, "east": 0},
        {"drone_id": 2, "north": 10, "east": 0}
    ]

    positions = [
        {
            "drone_id": 1,
            "north": 10,
            "east": 0,
            "row": 60,
            "col": 50
        },
        {
            "drone_id": 2,
            "north": 0,
            "east": 0,
            "row": 50,
            "col": 50
        }
    ]

    result = optimizer.optimize(
        drones, positions
    )

    assert result["total_distance_m"] == 0

    assert result["reassigned_drones"] == 2

    print("TEST 1 PASSED")

    print("\nTEST 2: LIVE TEN-DRONE ASSIGNMENT")

    live = json.loads(
        Path(
            "data/live_formation_positions.json"
        ).read_text()
    )

    adaptive = json.loads(
        Path(
            "data/adaptive_formation_report.json"
        ).read_text()
    )

    previous = json.loads(
        Path(
            "data/formation_transition_analysis.json"
        ).read_text()
    )

    selected = next(
        r for r in adaptive["results"]
        if r["formation_spacing_m"] == 9
    )

    assert live["all_grounded_and_disarmed"]

    assert selected["schedule"]["status"] == (
        "SCHEDULE_APPROVED"
    )

    result = optimizer.optimize(
        live["positions"],
        selected["formation"]["positions"]
    )

    print("\nOPTIMIZED ASSIGNMENTS")

    for a in result["assignments"]:

        print(
            f"D{a['drone_id']:02d} -> "
            f"Slot {a['formation_slot']:02d} | "
            f"Distance: {a['distance_m']:.2f} m"
        )

    assert len(result["assignments"]) == 10

    print("TEST 2 PASSED")

    print("\nTEST 3: UNIQUE ASSIGNMENTS")

    assert len({
        a["drone_id"]
        for a in result["assignments"]
    }) == 10

    assert len({
        a["formation_slot"]
        for a in result["assignments"]
    }) == 10

    print("TEST 3 PASSED")

    print("\nTEST 4: FORMATION PRESERVATION")

    original = {
        (p["north"], p["east"])
        for p in selected["formation"]["positions"]
    }

    optimized = {
        (a["goal_north"], a["goal_east"])
        for a in result["assignments"]
    }

    assert original == optimized

    print("TEST 4 PASSED")

    print("\nTEST 5: DISTANCE OPTIMIZATION")

    old = previous["total_displacement_m"]
    new = result["total_distance_m"]

    assert new <= old+1e-9

    saved = old-new

    improvement = (
        100*saved/old if old > 0 else 0
    )

    print("TEST 5 PASSED")

    print("\nTEST 6: FORMATION SEPARATION")

    points = np.array([
        [a["goal_north"], a["goal_east"]]
        for a in result["assignments"]
    ])

    minimum = min(
        np.linalg.norm(points[i]-points[j])
        for i in range(10)
        for j in range(i+1, 10)
    )

    assert minimum >= 9-1e-9

    print("TEST 6 PASSED")

    print("\nOPTIMIZATION RESULTS")

    print(f"Original displacement: {old:.2f} m")
    print(f"Optimized displacement: {new:.2f} m")
    print(f"Distance saved: {saved:.2f} m")
    print(f"Improvement: {improvement:.2f}%")

    print(
        "Reassigned drones:",
        result["reassigned_drones"]
    )

    print(
        "Maximum displacement:",
        round(result["maximum_distance_m"], 2),
        "m"
    )

    print(
        "Minimum formation separation:",
        round(minimum, 3),
        "m"
    )

    result["original_distance_m"] = old
    result["distance_saved_m"] = saved
    result["improvement_percent"] = improvement
    result["formation_separation_m"] = float(minimum)

    Path(
        "data/optimized_formation_assignment.json"
    ).write_text(
        json.dumps(result, indent=2)
    )

    print("\nOPTIMAL FORMATION ASSIGNMENT VERIFIED")
    print("NO FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
