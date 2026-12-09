import json
from copy import deepcopy

from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)


def cycle(cid, pid, status="EXECUTION_COMPLETED"):
    return {
        "cycle_id": cid,
        "plan_id": pid,
        "status": status,
        "completed_drones": [1, 2],
        "deferred_routes": {3: "CONFLICT"},
        "distance_m": 25.0
    }


def main():
    p = MissionProgress(
        started_at=10.0,
        initial_coverage={"observed_cells": 100}
    )

    p.append_cycle(cycle(1, 1))
    p.append_cycle(cycle(2, 3))

    assert p.completed_cycles == 2
    assert p.completed_tasks == 4
    assert p.total_distance == 50.0

    print("PASS: cumulative mission metrics")

    q = MissionProgress.restore(
        json.loads(json.dumps(p.capture()))
    )

    assert q.capture() == p.capture()
    assert q.next_cycle_id == 3
    assert q.previous_plan_id == 3

    print("PASS: JSON checkpoint round trip")

    assert q.participating_drones == [1, 2]
    assert q.deferred_drones == [3]

    print("PASS: participating and deferred drones")

    q.append_cycle(cycle(3, 4, "NO_FEASIBLE_ROUTES"))
    assert q.idle_cycles == 1

    q.append_cycle(cycle(4, 5, "EXECUTION_INTERRUPTED"))
    assert q.idle_cycles == 1

    q.append_cycle(cycle(5, 6))
    assert q.idle_cycles == 0

    print("PASS: idle and interrupted cycle accounting")

    cases = [
        ("duplicate cycle", cycle(5, 7)),
        ("old plan", cycle(6, 6)),
        ("invalid distance",
         dict(cycle(6, 7), distance_m=float("nan"))),
        ("duplicate drone",
         dict(cycle(6, 7), completed_drones=[1, 1]))
    ]

    for name, bad in cases:
        before = deepcopy(q.capture())

        try:
            q.append_cycle(bad)
        except ValueError:
            assert q.capture() == before
            print("PASS:", name, "rejected")
        else:
            raise AssertionError(name)

    bad = q.capture()
    bad["idle_cycles"] = 99

    try:
        MissionProgress.restore(bad)
    except ValueError:
        print("PASS: corrupted counter rejected")
    else:
        raise AssertionError("Invalid counter accepted")

    q.termination_reason = "CYCLE_LIMIT_REACHED"

    try:
        q.append_cycle(cycle(6, 7))
    except ValueError:
        print("PASS: terminated mission protected")
    else:
        raise AssertionError("Terminated mission modified")

    print("ALL 10 MISSION PROGRESS TESTS PASSED")


if __name__ == "__main__":
    main()
