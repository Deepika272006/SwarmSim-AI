import json
from copy import deepcopy
from types import SimpleNamespace

from backend.app.storage.recovery_task_state import (
    capture, validate
)


def reject(tasks, name):

    try:
        validate(tasks)
    except ValueError:
        print("PASS:", name)
    else:
        raise AssertionError(name)


def main():

    route = {
        "drone_id": 3,
        "target_key": "R060C070",
        "requested_target": {
            "north": 10.5,
            "east": 20.5,
            "row": 60,
            "col": 70
        },
        "waypoints": [{"north": 10.5}],
        "path": [(60, 70)],
        "execution_approved": False
    }

    executor = SimpleNamespace(
        running=False,
        priority_routes=[route]
    )

    tasks = capture(executor)

    assert len(tasks) == 1
    assert tasks[0]["drone_id"] == 3

    print("PASS: pending task captured")

    assert "waypoints" not in tasks[0]
    assert "path" not in tasks[0]
    assert "execution_approved" not in tasks[0]

    print("PASS: old movement commands excluded")

    assert validate(
        json.loads(json.dumps(tasks))
    ) == tasks

    print("PASS: JSON round trip")

    assert validate([]) == []

    print("PASS: empty task list supported")

    independent = validate(tasks)
    independent[0]["north"] = 99

    assert tasks[0]["north"] == 10.5

    print("PASS: independent task copy")

    reject(
        tasks + deepcopy(tasks),
        "duplicate assignment rejected"
    )

    for field, value, name in [
        ("drone_id", 99, "invalid drone rejected"),
        ("north", float("nan"), "nonfinite coordinate rejected"),
        ("east", 200, "geofence violation rejected"),
        ("row", -1, "invalid grid index rejected"),
        ("target_key", "", "empty target identity rejected")
    ]:

        invalid = deepcopy(tasks)
        invalid[0][field] = value

        reject(invalid, name)

    invalid = deepcopy(tasks)
    del invalid[0]["col"]

    reject(invalid, "missing target field rejected")

    executor.running = True

    try:
        capture(executor)
    except RuntimeError:
        print("PASS: active executor capture rejected")
    else:
        raise AssertionError("Active executor captured")

    print("\nALL 13 RECOVERY TASK STATE TESTS PASSED")


if __name__ == "__main__":
    main()
