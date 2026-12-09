"""Persist recovery task intent without replaying trajectories."""

import math
from copy import deepcopy


def validate(tasks):

    if not isinstance(tasks, list):
        raise ValueError("Invalid recovery task list")

    drones = set()
    targets = set()

    required = {
        "drone_id", "target_key",
        "north", "east", "row", "col"
    }

    for task in tasks:

        if not isinstance(task, dict):
            raise ValueError("Invalid task")

        if set(task) != required:
            raise ValueError("Invalid task fields")

        d = task["drone_id"]
        key = task["target_key"]

        if type(d) is not int or not 1 <= d <= 10:
            raise ValueError("Invalid drone identity")

        if not isinstance(key, str) or not key.strip():
            raise ValueError("Invalid target identity")

        if d in drones or key in targets:
            raise ValueError("Duplicate recovery assignment")

        for name in ("north", "east"):

            value = task[name]

            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
            ):
                raise ValueError("Invalid target coordinate")

        if not (
            -20 <= task["north"] <= 100
            and 0 <= task["east"] <= 150
        ):
            raise ValueError("Target outside geofence")

        for name in ("row", "col"):

            value = task[name]

            if type(value) is not int or not 0 <= value < 200:
                raise ValueError("Invalid grid coordinate")

        drones.add(d)
        targets.add(key)

    return deepcopy(tasks)


def capture(executor):

    if executor.running:
        raise RuntimeError("Executor is running")

    tasks = []

    for route in executor.priority_routes:

        tasks.append({
            "drone_id": route["drone_id"],
            "target_key": route["target_key"],
            **route["requested_target"]
        })

    return validate(tasks)


def replan(mission, tasks):

    tasks = validate(tasks)

    engine = mission.engine
    executor = mission.executor
    controller = engine.exploration_controller

    if (
        engine.phase != "EXPLORATION"
        or executor.running
        or executor.runtime_monitor.latched
        or not mission.stationary()
    ):
        raise RuntimeError("Unsafe replanning state")

    engine.require_safe()

    drones = {
        d["drone_id"]: d
        for d in controller.get_drones()
    }

    allocator = executor.feasibility_allocator

    routes = []
    outcomes = []

    for task in tasks:

        d = task["drone_id"]
        drone = drones[d]

        result = {
            "drone_id": d,
            "target_key": task["target_key"]
        }

        if (
            d in executor.isolated
            or controller.allocator.eligibility_reason(
                drone
            ) is not None
        ):

            result["status"] = "DRONE_INELIGIBLE"

        else:

            route = allocator.planner.plan(
                engine.maps[d], drone, task
            )

            if route["status"] != "PATH_FOUND":

                result["status"] = "ROUTE_REJECTED"
                result["reason"] = route.get("reason")

            else:

                check = allocator.validator.validate(
                    engine.maps[d],
                    drone,
                    route,
                    engine.environment
                )

                goal = route["observation_position"]

                conflict = any(
                    math.hypot(
                        goal["north"] - peer["north"],
                        goal["east"] - peer["east"]
                    ) < engine.minimum_separation
                    for peer_id, peer in drones.items()
                    if peer_id != d
                )

                if check["status"] != "CLEARANCE_PASSED":

                    result["status"] = "CLEARANCE_REJECTED"

                elif conflict:

                    result["status"] = "PEER_CONFLICT"

                elif route["distance_m"] <= 1e-6:

                    result["status"] = "ZERO_LENGTH_ROUTE"

                else:

                    routes.append(route)
                    result["status"] = "REPLANNED"

        outcomes.append(result)

    return routes, outcomes
