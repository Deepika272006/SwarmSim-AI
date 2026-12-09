"""Persist trajectory executor statistics."""

import math
from copy import deepcopy


COUNTERS = {
    "execution_requests",
    "completed_schedules",
    "interrupted_schedules",
    "completed_tasks",
    "simulation_steps"
}

DISTANCE = "distance_travelled_m"


def validate(stats):

    if not isinstance(stats, dict):
        raise ValueError("Invalid executor statistics")

    if set(stats) != COUNTERS | {DISTANCE}:
        raise ValueError("Invalid statistics fields")

    for key in COUNTERS:

        value = stats[key]

        if type(value) is not int or value < 0:
            raise ValueError(
                f"Invalid counter: {key}"
            )

    distance = stats[DISTANCE]

    if (
        type(distance) not in (int, float)
        or not math.isfinite(distance)
        or distance < 0
    ):
        raise ValueError("Invalid travelled distance")

    if (
        stats["completed_schedules"]
        + stats["interrupted_schedules"]
        > stats["execution_requests"]
    ):
        raise ValueError("Inconsistent schedule counters")

    return deepcopy(stats)


def capture(executor):

    if executor.running:
        raise RuntimeError("Executor is active")

    return validate(executor.stats)


def restore(executor, payload):

    if executor.running:
        raise RuntimeError("Executor is active")

    stats = validate(payload)

    executor.stats = stats
