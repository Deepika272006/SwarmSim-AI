"""Extract actual task assignments from planned routes."""

from backend.app.storage.recovery_task_state import validate


def capture_assignments(routes):

    tasks = []

    for route in routes:

        target = route["requested_target"]

        tasks.append({
            "drone_id": route["drone_id"],
            "target_key": route["target_key"],
            "north": target["north"],
            "east": target["east"],
            "row": target["row"],
            "col": target["col"]
        })

    return validate(tasks)


def scheduled_assignments(routes, scheduled_drones):

    tasks = capture_assignments(routes)

    scheduled = set(scheduled_drones)

    available = {
        task["drone_id"] for task in tasks
    }

    if not scheduled <= available:
        raise ValueError(
            "Scheduled drone has no route assignment"
        )

    return [
        task for task in tasks
        if task["drone_id"] in scheduled
    ]
