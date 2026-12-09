"""Track unfinished recovery task intent."""

from backend.app.storage.recovery_task_state import validate


def reconcile(pending, scheduled, completed_drones):
    """Remove only tasks confirmed completed."""

    pending = validate(pending)
    scheduled = validate(scheduled)

    completed = set(completed_drones)

    scheduled_ids = {
        task["drone_id"] for task in scheduled
    }

    if not completed <= scheduled_ids:
        raise ValueError(
            "Completion reported for unscheduled drone"
        )

    finished = {
        (task["drone_id"], task["target_key"])
        for task in scheduled
        if task["drone_id"] in completed
    }

    remaining = []
    outcomes = []

    for task in pending:

        identity = (
            task["drone_id"],
            task["target_key"]
        )

        if identity in finished:
            status = "COMPLETED"
        else:
            status = "PENDING"
            remaining.append(task)

        outcomes.append({
            "drone_id": task["drone_id"],
            "target_key": task["target_key"],
            "status": status
        })

    return remaining, outcomes


def partition_failed(pending, failed_drones):
    """Separate healthy assignments from lost assignments."""

    pending = validate(pending)

    failed = set(failed_drones)

    retained = []
    lost = []

    for task in pending:

        if task["drone_id"] in failed:
            lost.append(task)
        else:
            retained.append(task)

    return retained, lost


def merge(retained, reassigned):
    """Combine tasks without duplicate ownership."""

    return validate(
        validate(retained) + validate(reassigned)
    )
