import json
import math

from pathlib import Path


def main():

    live = json.loads(
        Path("data/live_formation_positions.json").read_text()
    )

    adaptive = json.loads(
        Path("data/adaptive_formation_report.json").read_text()
    )

    selected = next(
        r for r in adaptive["results"]
        if r["formation_spacing_m"] == 9
    )

    assert live["all_grounded_and_disarmed"]

    assert selected["schedule"]["status"] == "SCHEDULE_APPROVED"

    actual = {
        p["drone_id"]: p
        for p in live["positions"]
    }

    planned = {
        p["drone_id"]: p
        for p in selected["formation"]["positions"]
    }

    assert set(actual) == set(planned)
    assert len(actual) == 10

    print("="*60)
    print("SWARMSIM AI - FORMATION TRANSITION ANALYSIS")
    print("="*60)

    transitions = []

    for d in sorted(actual):

        start = actual[d]
        goal = planned[d]

        dn = goal["north"] - start["north"]
        de = goal["east"] - start["east"]

        distance = math.hypot(dn, de)

        heading = math.degrees(
            math.atan2(de, dn)
        ) % 360

        transitions.append({
            "drone_id": d,
            "start_north": start["north"],
            "start_east": start["east"],
            "goal_north": goal["north"],
            "goal_east": goal["east"],
            "displacement_m": distance,
            "heading_deg": heading
        })

        print(f"\nDRONE D{d:02d}")

        print(
            f"Actual:  N={start['north']:.2f}, "
            f"E={start['east']:.2f}"
        )

        print(
            f"Planned: N={goal['north']:.2f}, "
            f"E={goal['east']:.2f}"
        )

        print(f"Displacement: {distance:.2f} m")
        print(f"Heading: {heading:.2f} degrees")

    distances = [
        t["displacement_m"]
        for t in transitions
    ]

    print("\nTRANSITION STATISTICS")

    print("Total drones:", len(transitions))
    print("Total displacement:", round(sum(distances), 2), "m")
    print("Average displacement:", round(sum(distances)/10, 2), "m")
    print("Maximum displacement:", round(max(distances), 2), "m")
    print("Minimum displacement:", round(min(distances), 2), "m")

    report = {
        "formation_spacing_m": 9,
        "transitions": transitions,
        "total_displacement_m": sum(distances),
        "maximum_displacement_m": max(distances),
        "status": "ANALYSIS_ONLY"
    }

    Path(
        "data/formation_transition_analysis.json"
    ).write_text(
        json.dumps(report, indent=2)
    )

    print("\nFORMATION TRANSITION ANALYSIS COMPLETED")
    print("NO FLIGHT COMMANDS EXECUTED")


if __name__ == "__main__":
    main()
