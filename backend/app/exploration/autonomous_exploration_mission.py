import math

from copy import deepcopy

from backend.app.exploration.autonomous_trajectory_executor import (
    AutonomousTrajectoryExecutor
)

from backend.app.exploration.swarm_recovery import (
    SwarmRecovery
)

from backend.app.communication.network_healer import (
    NetworkHealer
)


class AutonomousExplorationMission:

    def __init__(
        self,
        engine,
        max_cycles=3,
        max_idle_cycles=3,
        approve_recovery=None,
        max_recoveries=2,
        approve_relay=None
    ):

        if not engine.autonomous_exploration:
            raise ValueError("Autonomous exploration required")

        if type(max_cycles) is not int or max_cycles <= 0:
            raise ValueError("Invalid exploration cycle limit")

        if type(max_idle_cycles) is not int or max_idle_cycles <= 0:
            raise ValueError("Invalid idle cycle limit")

        self.engine = engine

        self.max_cycles = max_cycles
        self.max_idle_cycles = max_idle_cycles

        # Preserve the same safety latch throughout
        # every exploration cycle.

        self.executor = AutonomousTrajectoryExecutor(
            engine
        )

        # No approver means no recovery: the old behaviour.
        self.recovery = SwarmRecovery(
            engine, approve_recovery, max_recoveries
        )

        self.healer = NetworkHealer(engine, approve_relay)

        self.cycles = []
        self.started = False
        self.checkpoint_manager = None

    def save_checkpoint(
        self, started, initial_coverage,
        boundary, termination_reason=None
    ):
        if self.checkpoint_manager is None:
            return

        from backend.app.storage.swarm_mission_progress import (
            MissionProgress
        )

        progress = MissionProgress(
            started_at=started,
            initial_coverage=initial_coverage
        )

        for cycle in self.cycles:
            progress.append_cycle(cycle)

        progress.termination_reason = termination_reason

        self.checkpoint_manager.save(
            self, progress, boundary
        )


    def coverage(self):

        observed = set()
        known_free = set()
        known_occupied = set()
        observations = set()

        for local_map in self.engine.maps.values():

            observations.update(
                local_map.observations
            )

            for cell in local_map.cell_evidence:

                observed.add(cell)

                probability = local_map.probability(
                    cell[0], cell[1]
                )

                if probability <= 0.3:
                    known_free.add(cell)

                elif probability >= 0.7:
                    known_occupied.add(cell)

        conflicting = known_free & known_occupied

        return {
            "observed_cells": len(observed),
            "known_free_cells":
                len(known_free-conflicting),
            "known_occupied_cells":
                len(known_occupied-conflicting),
            "conflicting_cells": len(conflicting),
            "unique_observations": len(observations)
        }

    def stationary(self):

        return all(
            math.hypot(
                s.north-s.target_north,
                s.east-s.target_east
            ) <= 1e-6
            and abs(
                s.altitude-s.target_altitude
            ) <= 1e-6
            for d, s in self.engine.sim.states.items()
            if d not in self.executor.isolated
        )

    def wait_for_plan(self, previous_plan_id):

        started = self.engine.sim.simulation_time

        timeout = (
            self.engine.exploration_controller
            .replan_interval + 2.0
        )

        while True:

            if self.executor.runtime_monitor.latched:
                return None

            if not self.stationary():
                raise RuntimeError(
                    "Unexpected movement between cycles"
                )

            self.engine.require_safe()

            plan = self.engine.get_exploration_plan()

            if (
                plan is not None
                and plan["plan_id"] > previous_plan_id
            ):
                return plan

            if (
                self.engine.sim.simulation_time-started
                >= timeout
            ):
                return None

            self.engine.step(0.1)

    def resume(self, progress):
        if not getattr(self, "_resume_approved", False):
            raise PermissionError("Continuation not approved")

        self._resume_approved = False

        if self.engine.phase != "EXPLORATION":
            raise RuntimeError("Invalid continuation phase")

        if self.executor.runtime_monitor.latched:
            raise RuntimeError("Safety latch active")

        if not self.stationary():
            raise RuntimeError("Swarm is moving")

        from backend.app.storage.recovery_resume_validator import (
            validate_recovery_resume
        )

        safety_review = validate_recovery_resume(self)

        approved = self._approved_resume_review

        for key in (
            "failed_drones",
            "isolated_drones",
            "healthy_drones",
            "recovery_verified"
        ):
            if safety_review[key] != approved[key]:
                raise RuntimeError("Approved swarm state changed")

        if progress.termination_reason is not None:
            raise RuntimeError("Mission already terminated")

        if progress.next_cycle_id > self.max_cycles:
            raise RuntimeError("Cycle limit reached")

        if progress.idle_cycles >= self.max_idle_cycles:
            raise RuntimeError("Idle limit reached")

        self.engine.require_safe()

        if self.checkpoint_manager is None:
            raise RuntimeError("Checkpoint manager required")

        latest = self.checkpoint_manager.latest()

        if latest["revision"] != self.checkpoint_manager.revision:
            raise RuntimeError("Checkpoint revision changed")

        from backend.app.storage.swarm_mission_progress import (
            MissionProgress
        )

        saved = MissionProgress.restore(
            latest["state"]["progress"]
        )

        if saved.capture() != progress.capture():
            raise RuntimeError("Mission progress changed")

        from backend.app.storage import recovery_task_state

        pending = recovery_task_state.validate(
            getattr(self, "pending_recovery_tasks", [])
        )

        if pending != approved["pending_recovery_tasks"]:
            raise RuntimeError("Approved pending tasks changed")

        if self.executor.priority_routes:
            raise RuntimeError("Stale priority routes detected")

        if latest["state"]["checkpoint_boundary"] != (
            approved["checkpoint_boundary"]
        ):
            raise RuntimeError("Checkpoint boundary changed")

        if self.engine.sim.simulation_time != (
            approved["simulation_time"]
        ):
            raise RuntimeError("Simulation clock changed")

        validate_recovery_resume(self)

        return self._execute_mission(progress)

    def run(self):
        return self._execute_mission()

    def _execute_mission(self, progress=None):

        if progress is None:
            if self.started:
                raise RuntimeError(
                    "Mission controller cannot be reused"
                )

            if self.engine.phase != "IDLE":
                raise RuntimeError("Mission must start from IDLE")

            self.started = True

            started = self.engine.sim.simulation_time
            initial_coverage = None
            previous_plan_id = 0
            idle_cycles = 0
            completed_tasks = 0
            completed_cycles = 0
            total_distance = 0.0
            participating_drones = set()
            deferred_drones = set()
            first_cycle = 1

        else:
            self.started = True
            self.cycles = deepcopy(progress.cycles)
            started = progress.started_at
            initial_coverage = deepcopy(
                progress.initial_coverage
            )
            previous_plan_id = progress.previous_plan_id
            idle_cycles = progress.idle_cycles
            completed_tasks = progress.completed_tasks
            completed_cycles = progress.completed_cycles
            total_distance = progress.total_distance
            participating_drones = set(
                progress.participating_drones
            )
            deferred_drones = set(
                progress.deferred_drones
            )
            first_cycle = progress.next_cycle_id

        final_coverage = None
        termination_reason = None

        def cancellation_requested():
            return bool(
                getattr(self, "cancel_requested", False)
            )

        try:

            if progress is None:
                self.engine.preflight()
                self.engine.takeoff()

                self.engine.scan_swarm()
                self.engine.step(0.1)

                initial_coverage = self.coverage()

                self.engine.transition("EXPLORATION")

                self.engine.step(0.1)

                self.engine.record(
                    "AUTONOMOUS_MISSION_STARTED",
                    max_cycles=self.max_cycles
                )

                self.save_checkpoint(
                    started, initial_coverage,
                    "MISSION_INITIALIZED"
                )

            else:
                self.engine.record(
                    "AUTONOMOUS_MISSION_RESUMED",
                    next_cycle_id=first_cycle,
                    previous_plan_id=previous_plan_id
                )

            for cycle_id in range(
                first_cycle, self.max_cycles+1
            ):

                if self.executor.runtime_monitor.latched:

                    termination_reason = "SAFETY_LATCHED"
                    break

                if cancellation_requested():
                    termination_reason = "USER_CANCELLED"
                    break

                plan = self.wait_for_plan(
                    previous_plan_id
                )

                if plan is None:

                    termination_reason = "NO_NEW_PLAN"
                    break

                previous_plan_id = plan["plan_id"]

                before = self.coverage()

                self.engine.record(
                    "EXPLORATION_CYCLE_STARTED",
                    cycle_id=cycle_id,
                    plan_id=previous_plan_id
                )

                self.executor.use_feasibility_allocation = (
                    completed_cycles > 0
                    or bool(self.executor.isolated)
                )

                from backend.app.storage import recovery_task_state
                from backend.app.storage import recovery_task_lifecycle

                pending = recovery_task_lifecycle.merge(
                    getattr(self, "pending_recovery_tasks", []),
                    recovery_task_state.capture(self.executor)
                )

                self.executor.priority_routes = []
                self.pending_recovery_tasks = pending

                if pending:

                    routes, outcomes = recovery_task_state.replan(
                        self, pending
                    )

                    self.executor.priority_routes = routes
                    self.executor.use_feasibility_allocation = True

                    self.engine.record(
                        "RECOVERY_TASKS_REPLANNED",
                        outcomes=outcomes
                    )

                result = self.executor.execute()

                self.executor.priority_routes = []

                self.pending_recovery_tasks, outcomes = (
                    recovery_task_lifecycle.reconcile(
                        pending,
                        result.get("actual_assignments", []),
                        result.get("completed_drones", [])
                    )
                )

                if outcomes:

                    self.engine.record(
                        "RECOVERY_TASK_LIFECYCLE_UPDATED",
                        outcomes=outcomes
                    )

                after = self.coverage()

                status = result["status"]

                completed = result.get(
                    "completed_drones", []
                )

                deferred = result.get(
                    "deferred_routes", {}
                )

                distance = result.get(
                    "total_distance_m", 0.0
                )

                completed_tasks += len(completed)
                total_distance += distance

                participating_drones.update(completed)
                deferred_drones.update(deferred)

                cycle = {
                    "cycle_id": cycle_id,
                    "plan_id": previous_plan_id,
                    "allocation_id": result.get("allocation_id"),
                    "status": status,
                    "reason": result.get("reason"),
                    "completed_drones": completed,
                    "deferred_routes": deferred,
                    "distance_m": distance,
                    "new_scans": result.get(
                        "new_scans", 0
                    ),
                    "coverage_before": before,
                    "coverage_after": after,
                    "new_observed_cells":
                        after["observed_cells"]
                        - before["observed_cells"],
                    "minimum_separation_m":
                        result.get(
                            "measured_minimum_separation_m"
                        )
                }

                self.cycles.append(cycle)

                self.engine.record(
                    "EXPLORATION_CYCLE_FINISHED",
                    **deepcopy(cycle)
                )

                print(
                    f"CYCLE {cycle_id} | "
                    f"PLAN {previous_plan_id} | "
                    f"{status} | "
                    f"TASKS {len(completed)} | "
                    f"DISTANCE {distance:.3f}m | "
                    f"NEW CELLS "
                    f"{cycle['new_observed_cells']}",
                    flush=True
                )

                if status == "EXECUTION_INTERRUPTED":

                    recovered = self.recovery.recover(
                        self.executor, plan, result,
                        pending=self.pending_recovery_tasks
                    )

                    if recovered is not None:
                        self.executor = recovered

                        self.pending_recovery_tasks = (
                            recovery_task_lifecycle.merge(
                                recovered.retained_recovery_tasks,
                                recovery_task_state.capture(recovered)
                            )
                        )

                        recovered.priority_routes = []

                        self.save_checkpoint(
                            started, initial_coverage,
                            "RECOVERY_COMPLETED"
                        )

                        continue

                    termination_reason = (
                        "SAFETY_INTERRUPTION"
                    )

                    break

                if status == "EXECUTION_COMPLETED":

                    completed_cycles += 1
                    idle_cycles = 0

                else:

                    idle_cycles += 1

                if idle_cycles >= self.max_idle_cycles:

                    termination_reason = (
                        "NO_FEASIBLE_PROGRESS"
                    )

                    break

                if cancellation_requested():
                    termination_reason = "USER_CANCELLED"
                    break

                self.healer.heal(self.executor)

                if self.executor.runtime_monitor.latched:

                    termination_reason = "SAFETY_INTERRUPTION"
                    break

                if not self.stationary():

                    raise RuntimeError(
                        "Residual movement after cycle"
                    )

                self.save_checkpoint(
                    started, initial_coverage,
                    "CYCLE_COMPLETED"
                )

            if (
                cancellation_requested()
                and not self.executor.runtime_monitor.latched
                and termination_reason in (
                    None, "NO_NEW_PLAN",
                    "NO_FEASIBLE_PROGRESS"
                )
            ):
                termination_reason = "USER_CANCELLED"

            if termination_reason is None:

                termination_reason = "CYCLE_LIMIT_REACHED"

            final_coverage = self.coverage()

            if self.executor.runtime_monitor.latched:

                # Do not automatically resume or land
                # after an unreviewed safety interruption.

                self.engine.abort(
                    termination_reason
                )

            else:

                self.engine.require_safe()
                self.engine.land(self.executor.isolated)

            self.engine.record(
                "AUTONOMOUS_MISSION_FINISHED",
                termination_reason=termination_reason,
                completed_cycles=completed_cycles,
                completed_tasks=completed_tasks
            )

            if self.stationary():
                self.save_checkpoint(
                    started, initial_coverage,
                    "MISSION_FINISHED",
                    termination_reason
                )

        except Exception as error:

            self.engine.abort(str(error))
            raise

        return {
            "mission_status": (
                "ABORTED"
                if termination_reason == "USER_CANCELLED"
                else self.engine.phase
            ),
            "termination_reason": termination_reason,
            "cycles_attempted": len(self.cycles),
            "cycles_completed": completed_cycles,
            "completed_tasks": completed_tasks,
            "participating_drones":
                sorted(participating_drones),
            "previously_deferred_drones":
                sorted(deferred_drones),
            "deferred_drones_later_participating":
                sorted(
                    deferred_drones
                    & participating_drones
                ),
            "total_distance_m": total_distance,
            "initial_coverage": initial_coverage,
            "final_coverage": final_coverage,
            "coverage_gain_cells":
                final_coverage["observed_cells"]
                - initial_coverage["observed_cells"],
            "minimum_separation_m":
                self.engine.minimum_observed_separation,
            "simulation_duration_s":
                self.engine.sim.simulation_time-started,
            "cycles": deepcopy(self.cycles),
            "executor_metrics":
                self.executor.metrics(),
            "network_healing": deepcopy(self.healer.history),
            "isolated_drones": sorted(self.executor.isolated),
            "recoveries": deepcopy(self.recovery.history),
            "healthy_landing_verified": (
                self.engine.phase == "COMPLETED"
                and all(
                    not s.armed and s.altitude <= 0.001
                    for d, s in self.engine.sim.states.items()
                    if d not in self.executor.isolated
                )
            ),
            "landing_verified": (
                self.engine.phase == "COMPLETED"
                and all(
                    not s.armed
                    and s.altitude <= 0.001
                    for s in self.engine.sim.states.values()
                )
            )
        }
