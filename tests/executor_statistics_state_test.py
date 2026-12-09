import json
from copy import deepcopy
from types import SimpleNamespace

from backend.app.storage.executor_statistics_state import (
    capture, restore, validate
)


def main():

    stats = {
        "execution_requests": 5,
        "completed_schedules": 3,
        "interrupted_schedules": 1,
        "completed_tasks": 12,
        "simulation_steps": 358,
        "distance_travelled_m": 211.539
    }

    executor = SimpleNamespace(
        running=False,
        stats=deepcopy(stats)
    )

    saved = capture(executor)

    assert saved == stats

    print("PASS: statistics captured")

    payload = json.loads(json.dumps(saved))

    fresh = SimpleNamespace(
        running=False,
        stats={}
    )

    restore(fresh, payload)

    assert fresh.stats == stats

    print("PASS: statistics restored")

    fresh.stats["completed_tasks"] += 1

    assert fresh.stats["completed_tasks"] == 13
    assert saved["completed_tasks"] == 12

    print("PASS: counters continue independently")

    cases = [
        (
            "completed_tasks", -1,
            "negative counter rejected"
        ),
        (
            "simulation_steps", 1.5,
            "fractional counter rejected"
        ),
        (
            "execution_requests", True,
            "boolean counter rejected"
        ),
        (
            "distance_travelled_m", float("nan"),
            "nonfinite distance rejected"
        ),
        (
            "distance_travelled_m", -10,
            "negative distance rejected"
        ),
        (
            "completed_schedules", 99,
            "inconsistent schedules rejected"
        )
    ]

    for field, value, name in cases:

        invalid = deepcopy(saved)
        invalid[field] = value

        before = deepcopy(fresh.stats)

        try:
            restore(fresh, invalid)
        except ValueError:
            assert fresh.stats == before
            print("PASS:", name)
        else:
            raise AssertionError(name)

    invalid = deepcopy(saved)
    del invalid["simulation_steps"]

    try:
        validate(invalid)
    except ValueError:
        print("PASS: missing counter rejected")
    else:
        raise AssertionError("Missing counter accepted")

    executor.running = True

    try:
        capture(executor)
    except RuntimeError:
        print("PASS: active executor capture rejected")
    else:
        raise AssertionError("Active executor captured")

    print("\nALL 11 EXECUTOR STATISTICS TESTS PASSED")


if __name__ == "__main__":
    main()
