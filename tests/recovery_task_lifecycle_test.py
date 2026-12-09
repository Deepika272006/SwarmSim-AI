from copy import deepcopy

from backend.app.storage.recovery_task_lifecycle import (
    reconcile, partition_failed, merge
)


def task(d, key):

    return {
        "drone_id": d,
        "target_key": key,
        "north": 40.5,
        "east": 0.5,
        "row": 90,
        "col": 50
    }


def main():

    first = task(4, "TARGET-A")
    second = task(3, "TARGET-B")

    pending = [first, second]

    remaining, outcomes = reconcile(
        pending, pending, [4]
    )

    assert remaining == [second]

    print("PASS: completed task removed")

    assert outcomes[0]["status"] == "COMPLETED"

    print("PASS: completion outcome recorded")

    assert outcomes[1]["status"] == "PENDING"

    print("PASS: unfinished task retained")

    remaining, _ = reconcile(
        pending, [], []
    )

    assert remaining == pending

    print("PASS: rejected schedule preserves tasks")

    remaining, _ = reconcile(
        pending, [first], []
    )

    assert remaining == pending

    print("PASS: interrupted task preserved")

    remaining, _ = reconcile(
        pending,
        [task(4, "OTHER-TARGET")],
        [4]
    )

    assert remaining == pending

    print("PASS: unrelated completion cannot remove task")

    remaining, _ = reconcile(
        pending, pending, [3, 4]
    )

    assert remaining == []

    print("PASS: fully completed queue cleared")

    retained, lost = partition_failed(
        pending, [4]
    )

    assert retained == [second]
    assert lost == [first]

    print("PASS: failed drone task isolated")

    reassigned = deepcopy(first)
    reassigned["drone_id"] = 7

    combined = merge(
        retained, [reassigned]
    )

    assert len(combined) == 2
    assert combined[1]["drone_id"] == 7

    print("PASS: replacement assignment merged")

    try:
        merge(retained, [second])
    except ValueError:
        print("PASS: duplicate assignment rejected")
    else:
        raise AssertionError("Duplicate accepted")

    try:
        reconcile(pending, [first], [9])
    except ValueError:
        print("PASS: unscheduled completion rejected")
    else:
        raise AssertionError("Invalid completion accepted")

    assert pending == [first, second]

    print("PASS: original task queue unchanged")

    print("\nALL 12 TASK LIFECYCLE TESTS PASSED")


if __name__ == "__main__":
    main()
