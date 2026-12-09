from backend.app.storage.execution_assignment_state import (
    capture_assignments,
    scheduled_assignments
)


def route(d, key):

    return {
        "drone_id": d,
        "target_key": key,
        "requested_target": {
            "north": 40.5,
            "east": 0.5,
            "row": 90,
            "col": 50
        },
        "waypoints": [],
        "execution_approved": False
    }


def main():

    routes = [
        route(4, "R090C050"),
        route(3, "R030C050")
    ]

    tasks = capture_assignments(routes)

    assert len(tasks) == 2

    print("PASS: actual assignments captured")

    assert tasks[0]["target_key"] == "R090C050"

    print("PASS: target identity preserved")

    assert tasks[0]["drone_id"] == 4

    print("PASS: drone identity preserved")

    assert "waypoints" not in tasks[0]
    assert "execution_approved" not in tasks[0]

    print("PASS: trajectory authorization excluded")

    selected = scheduled_assignments(routes, [4])

    assert len(selected) == 1
    assert selected[0]["drone_id"] == 4

    print("PASS: scheduled assignment identified")

    assert scheduled_assignments(routes, []) == []

    print("PASS: rejected schedule has no assignments")

    assert len(
        scheduled_assignments(routes, [3, 4])
    ) == 2

    print("PASS: multiple scheduled assignments")

    try:
        scheduled_assignments(routes, [9])
    except ValueError:
        print("PASS: unknown scheduled drone rejected")
    else:
        raise AssertionError("Unknown drone accepted")

    try:
        capture_assignments([routes[0], routes[0]])
    except ValueError:
        print("PASS: duplicate route rejected")
    else:
        raise AssertionError("Duplicate accepted")

    tasks[0]["north"] = 99

    assert routes[0]["requested_target"]["north"] == 40.5

    print("PASS: independent assignment storage")

    print("\nALL 10 EXECUTION ASSIGNMENT TESTS PASSED")


if __name__ == "__main__":
    main()
