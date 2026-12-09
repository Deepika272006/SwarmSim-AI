"""Stage 7.7: reviewed recovery after a drone failure.

The latched executor is never reset. A new one is created only after the
swarm is verified stationary and safe AND an approver says yes.
"""
import math


class SwarmRecovery:

    # Only these interruption reasons can be a plain drone failure.
    RECOVERABLE = ("SWARM_HEALTH_CHANGED", "DRONE_UNAVAILABLE")

    def __init__(self, engine, approve=None, max_recoveries=2,
                 settle_time=3.0):
        self.engine = engine
        self.approve = approve
        self.max_recoveries = max_recoveries
        self.settle_time = settle_time
        self.history = []

    def recover(self, executor, plan, result, pending=None):
        """Return a new executor, or None to leave the mission stopped."""
        engine = self.engine
        failed = {d for d, s in engine.sim.states.items() if s.failed}
        new = failed - executor.isolated
        reason = result.get("reason") or ""

        if (
            self.approve is None
            or len(self.history) >= self.max_recoveries
            or not new
            or not (
                any(r in reason for r in self.RECOVERABLE)
                # failed between cycles: caught before any movement
                or reason in {f"D{d:02d}: FLIGHT_STATE_CHANGED" for d in new}
            )
        ):
            return None

        engine.transition("RECOVERY")

        done = set(result.get("completed_drones", []))
        diagnostics = result.get("allocation_diagnostics")
        assignments = result.get("actual_assignments")

        if assignments is None:

            assignments = (
                diagnostics["assignments"] if diagnostics
                else plan["allocation"]["assignments"]
            )
        scheduled = set(result.get("scheduled_drones", []))
        lost = [
            dict(a) for a in assignments
            if a["drone_id"] in new & (scheduled - done)
        ]

        from backend.app.storage.recovery_task_state import validate

        pending = validate(pending or [])

        retained = [
            task for task in pending
            if task["drone_id"] not in failed
        ]

        lost_by_target = {
            task["target_key"]: task
            for task in pending
            if task["drone_id"] in failed
        }

        retained_keys = {
            task["target_key"] for task in retained
        }

        for task in lost:
            if task["target_key"] not in retained_keys:
                lost_by_target.setdefault(
                    task["target_key"], task
                )

        lost = list(lost_by_target.values())

        # Let role replacement and map sharing run while all hold.
        start = engine.sim.simulation_time
        while engine.sim.simulation_time - start < self.settle_time:
            engine.step(0.1)

        report = {
            "failed_drones": sorted(failed),
            "newly_failed": sorted(new),
            "interruption_reason": reason,
            "preserved_completed_drones": sorted(done),
            "unfinished_targets": [a["target_key"] for a in lost],
            "checks": self.verify(failed),
        }
        report["verified"] = all(report["checks"].values())
        report["approved"] = bool(
            report["verified"] and self.approve(dict(report))
        )
        self.history.append(report)
        engine.record("RECOVERY_REVIEWED", **report)

        if not report["approved"]:
            return None

        engine.transition("EXPLORATION")
        engine.step(0.1)

        fresh = type(executor)(
            engine, executor.max_step, isolated=failed
        )
        from backend.app.storage import executor_statistics_state

        executor_statistics_state.restore(
            fresh,
            executor_statistics_state.capture(executor)
        )

        fresh.use_feasibility_allocation = True
        fresh.priority_routes, report["reassignments"] = self.reassign(
            fresh,
            lost,
            reserved={
                task["drone_id"] for task in retained
            }
        )

        reassigned_keys = {
            route["target_key"]
            for route in fresh.priority_routes
        }

        report["unresolved_tasks"] = [
            dict(task) for task in lost
            if task["target_key"] not in reassigned_keys
        ]

        fresh.retained_recovery_tasks = retained
        engine.record(
            "TASKS_REASSIGNED", reassignments=report["reassignments"]
        )
        return fresh

    def verify(self, failed):
        engine = self.engine
        healthy = {
            d: s for d, s in engine.sim.states.items() if d not in failed
        }
        return {
            "swarm_safety": engine.safety_check()["approved"],
            "healthy_stationary": all(
                math.hypot(s.north - s.target_north,
                           s.east - s.target_east) <= 1e-6
                and abs(s.altitude - s.target_altitude) <= 1e-6
                for s in healthy.values()
            ),
            "healthy_airborne": all(
                s.armed and not s.landing and s.altitude >= 5
                for s in healthy.values()
            ),
            "battery_reserve": all(
                s.battery >= 30 for s in healthy.values()
            ),
            "no_new_failure": failed == {
                d for d, s in engine.sim.states.items() if s.failed
            },
        }

    def reassign(self, executor, lost, reserved=None):
        """Give each lost target to the best drone with a safe route."""
        engine = self.engine
        controller = engine.exploration_controller
        allocator = executor.feasibility_allocator
        drones = controller.get_drones()
        routes, records = [], []
        used = set(reserved or ()) | set(executor.isolated)

        for target in lost:
            options = []

            for drone in drones:
                d = drone["drone_id"]

                if d in used or controller.allocator.eligibility_reason(
                    drone
                ) is not None:
                    continue

                route = allocator.planner.plan(
                    engine.maps[d], drone, {**target, "drone_id": d}
                )

                if route["status"] != "PATH_FOUND":
                    continue

                if allocator.validator.validate(
                    engine.maps[d], drone, route, engine.environment
                )["status"] != "CLEARANCE_PASSED":
                    continue

                goal = route["observation_position"]

                if route["distance_m"] <= 1e-6 or any(
                    math.hypot(goal["north"] - p["north"],
                               goal["east"] - p["east"])
                    < engine.minimum_separation
                    for p in drones if p["drone_id"] != d
                ):
                    continue

                workload = engine.role_controller.workloads[d]
                role = 1.0 if drone["role"] == "SCOUT" else 0.8
                score = (
                    0.35 * drone["battery"] / 100
                    + 0.40 / (1 + route["distance_m"] / 20)
                    + 0.15 * role
                    + 0.10 / (1 + workload)
                )
                options.append((score, -d, d, route))

            if not options:
                records.append({
                    "target_key": target["target_key"],
                    "from": target["drone_id"],
                    "to": None,
                    "reason": "NO_SAFE_REPLACEMENT",
                })
                continue

            score, _, d, route = max(options, key=lambda o: o[:2])
            used.add(d)
            routes.append(route)
            records.append({
                "target_key": target["target_key"],
                "from": target["drone_id"],
                "to": d,
                "score": round(score, 4),
                "distance_m": route["distance_m"],
                "candidates": len(options),
            })

        return routes, records
