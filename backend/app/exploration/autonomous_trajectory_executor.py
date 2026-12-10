import math
import numpy as np

from itertools import combinations

from backend.app.exploration.distributed_safe_path_planner import (
    DistributedSafePathPlanner
)

from backend.app.exploration.multi_drone_trajectory_coordinator import (
    MultiDroneTrajectoryCoordinator
)

from backend.app.exploration.distributed_map_adapter import (
    DistributedMapAdapter
)


from backend.app.exploration.runtime_safety_monitor import (
    RuntimeSafetyMonitor
)


from backend.app.exploration.feasibility_aware_allocator import (
    FeasibilityAwareAllocator
)


class AutonomousTrajectoryExecutor:

    def __init__(self, engine, max_step=0.1, isolated=()):

        if not engine.autonomous_exploration:
            raise ValueError("Autonomous exploration required")

        if not math.isfinite(max_step) or not 0 < max_step <= 0.1:
            raise ValueError("Invalid execution step")

        self.engine = engine
        self.max_step = max_step

        # Failed drones reviewed by recovery: frozen obstacles.
        self.isolated = frozenset(isolated)
        self.priority_routes = []
        self.speed = engine.sim.horizontal_speed

        self.planner = DistributedSafePathPlanner()

        self.feasibility_allocator = FeasibilityAwareAllocator(
            engine
        )

        self.use_feasibility_allocation = False

        self.coordinator = MultiDroneTrajectoryCoordinator(
            speed=self.speed,
            minimum_separation=engine.minimum_separation,
            target_spacing=max(
                8.0, engine.minimum_separation
            )
        )

        self.runtime_monitor = RuntimeSafetyMonitor(
            engine,
            self.check_segment,
            isolated=self.isolated
        )

        self.running = False
        self.events = []

        self.stats = {
            "execution_requests": 0,
            "completed_schedules": 0,
            "interrupted_schedules": 0,
            "completed_tasks": 0,
            "simulation_steps": 0,
            "distance_travelled_m": 0.0
        }

    def record(self, event, **details):

        item = self.engine.record(
            event, **details
        )

        self.events.append(item)

    def position(self, drone_id):

        state = self.engine.sim.states[drone_id]

        return np.array([
            state.north,
            state.east
        ], dtype=float)

    def stop_all(self):

        for drone_id, state in (
            self.engine.sim.states.items()
        ):

            if not state.failed:
                self.engine.sim.hold(drone_id)

    def segment_distance(self, a, b, c, d):

        relative_start = a-c

        relative_change = (b-a)-(d-c)

        denominator = float(np.dot(
            relative_change,
            relative_change
        ))

        if denominator < 1e-15:
            fraction = 0.0
        else:
            fraction = float(np.clip(
                -np.dot(
                    relative_start,
                    relative_change
                ) / denominator,
                0.0,
                1.0
            ))

        return float(np.linalg.norm(
            relative_start
            + fraction*relative_change
        ))

    def check_segment(self, drone_id, a, b):

        # Conservative swept bounding-box check.
        # Unknown and uncertain cells are blocked.

        grid = DistributedMapAdapter(
            self.engine.maps[drone_id]
        )

        probabilities = grid.get_probability_map()
        observed = grid.get_observed_mask()

        clearance = 1.5

        lower = np.minimum(a, b)-clearance
        upper = np.maximum(a, b)+clearance

        if (
            lower[0] < -20
            or upper[0] > 100
            or lower[1] < 0
            or upper[1] > 150
        ):
            raise RuntimeError(
                f"D{drone_id:02d}: GEOFENCE_CLEARANCE"
            )

        r0 = math.floor(
            (lower[0]-grid.origin_north)
            / grid.resolution
        )

        r1 = math.floor(
            (upper[0]-grid.origin_north)
            / grid.resolution
        )

        c0 = math.floor(
            (lower[1]-grid.origin_east)
            / grid.resolution
        )

        c1 = math.floor(
            (upper[1]-grid.origin_east)
            / grid.resolution
        )

        if (
            r0 < 0 or c0 < 0
            or r1 >= probabilities.shape[0]
            or c1 >= probabilities.shape[1]
        ):
            raise RuntimeError("MAP_BOUNDARY_CLEARANCE")

        # Check candidate cells using the exact
        # segment-to-rectangle distance.

        def point_segment_distance(p, x, y):

            vector = y-x
            length = float(np.dot(vector, vector))

            if length < 1e-15:
                return float(np.linalg.norm(p-x))

            t = float(np.clip(
                np.dot(p-x, vector)/length,
                0.0, 1.0
            ))

            return float(np.linalg.norm(
                p-(x+t*vector)
            ))

        def rectangle_distance(lo, hi):

            direction = b-a
            enter, leave = 0.0, 1.0
            intersects = True

            for axis in range(2):

                if abs(direction[axis]) < 1e-15:

                    if not lo[axis] <= a[axis] <= hi[axis]:
                        intersects = False
                        break

                else:

                    t0 = (
                        lo[axis]-a[axis]
                    ) / direction[axis]

                    t1 = (
                        hi[axis]-a[axis]
                    ) / direction[axis]

                    enter = max(enter, min(t0, t1))
                    leave = min(leave, max(t0, t1))

                    if enter > leave:
                        intersects = False
                        break

            if intersects:
                return 0.0

            distances = [
                float(np.linalg.norm(
                    p-np.clip(p, lo, hi)
                ))
                for p in (a, b)
            ]

            for n in (lo[0], hi[0]):
                for e in (lo[1], hi[1]):

                    distances.append(
                        point_segment_distance(
                            np.array([n, e]), a, b
                        )
                    )

            return min(distances)

        for r in range(max(0, r0-1), r1+1):

            for c in range(max(0, c0-1), c1+1):

                if observed[r, c] and probabilities[r, c] <= 0.3:
                    continue

                lo = np.array([
                    grid.origin_north+r*grid.resolution,
                    grid.origin_east+c*grid.resolution
                ])

                hi = lo+grid.resolution

                if rectangle_distance(lo, hi) <= clearance:

                    raise RuntimeError(
                        f"D{drone_id:02d}: "
                        "LOCAL_MAP_CLEARANCE_CHANGED"
                    )

        for obstacle in self.engine.environment.obstacles:

            lo = np.array([
                obstacle["north_min"],
                obstacle["east_min"]
            ])

            hi = np.array([
                obstacle["north_max"],
                obstacle["east_max"]
            ])

            if rectangle_distance(lo, hi) <= clearance:

                raise RuntimeError(
                    f"D{drone_id:02d}: "
                    "ENVIRONMENT_CLEARANCE_FAILED"
                )

    def execute(self):

        self.stats["execution_requests"] += 1

        if self.runtime_monitor.latched:

            return {
                "status": "EXECUTION_REJECTED",
                "reason": "RUNTIME_SAFETY_LATCHED"
            }

        if self.running:
            raise RuntimeError("Execution already active")

        if self.engine.phase != "EXPLORATION":

            return {
                "status": "EXECUTION_REJECTED",
                "reason": "INVALID_MISSION_PHASE"
            }

        self.engine.require_safe()

        plan = self.engine.get_exploration_plan()

        if not plan:

            return {
                "status": "EXECUTION_REJECTED",
                "reason": "NO_EXPLORATION_PLAN"
            }

        controller = self.engine.exploration_controller

        drones = {
            d["drone_id"]: d
            for d in controller.get_drones()
        }

        allocation_diagnostics = None
        allocation_id = None

        if self.use_feasibility_allocation:

            fresh_drones = controller.get_drones()

            fresh_plans = {}

            for drone in fresh_drones:

                if controller.allocator.eligibility_reason(
                    drone
                ) is not None:
                    continue

                drone_id = drone["drone_id"]

                fresh_plans[drone_id] = (
                    controller.generator.plan(
                        self.engine.maps[drone_id],
                        drone
                    )
                )

            allocation_diagnostics = (
                self.feasibility_allocator.allocate(
                    fresh_drones,
                    fresh_plans
                )
            )

            routes = allocation_diagnostics["routes"]

            if self.priority_routes:

                taken = {r["drone_id"] for r in self.priority_routes}
                goals = [
                    r["observation_position"]
                    for r in self.priority_routes
                ]

                routes = list(self.priority_routes) + [
                    r for r in routes
                    if r["drone_id"] not in taken
                    and all(
                        math.hypot(
                            r["observation_position"]["north"] - g["north"],
                            r["observation_position"]["east"] - g["east"]
                        ) >= 8.0
                        for g in goals
                    )
                ]

                self.priority_routes = []

            allocation_id = "FA-{}".format(
                self.feasibility_allocator.stats["allocation_cycles"]
            )

            self.record(
                "FEASIBILITY_ALLOCATION_COMPLETED",
                plan_id=plan["plan_id"],
                allocation_id=allocation_id,
                assigned_drones=(
                    allocation_diagnostics["assigned_drones"]
                ),
                feasible_candidates=(
                    allocation_diagnostics["feasible_candidates"]
                ),
                rejection_reasons=(
                    allocation_diagnostics["rejection_reasons"]
                )
            )

        else:

            routes = []

            for assignment in plan["allocation"]["assignments"]:

                drone_id = assignment["drone_id"]

                route = self.planner.plan(
                    self.engine.maps[drone_id],
                    drones[drone_id],
                    assignment
                )

                if route["status"] == "PATH_FOUND":
                    routes.append(route)

        schedule = self.coordinator.coordinate(
            self.engine, routes
        )

        if schedule["status"] != "SCHEDULE_APPROVED":

            return {
                "status": "EXECUTION_REJECTED",
                "reason": schedule["reason"],
                "schedule": schedule,
                "allocation_diagnostics": allocation_diagnostics
            }

        from backend.app.storage.execution_assignment_state import (
            scheduled_assignments
        )

        actual_assignments = scheduled_assignments(
            routes,
            schedule["scheduled_drones"]
        )

        trajectories = schedule["trajectories"]
        moving = schedule["scheduled_drones"]

        started = self.engine.sim.simulation_time

        health = controller.health_signature(
            controller.get_drones()
        )

        duration = schedule["mission_duration_s"]

        elapsed = 0.0
        steps = 0
        completed = []
        travelled = {d: 0.0 for d in moving}

        minimum = self.engine.sim.minimum_separation()

        maximum_error = 0.0

        initial_scans = len(
            self.engine.scan_reports
        )

        initial_positions = {
            d: self.position(d).tolist()
            for d in trajectories
        }

        self.running = True

        self.record(
            "AUTONOMOUS_EXECUTION_STARTED",
            plan_id=plan["plan_id"],
            allocation_id=allocation_id,
            moving_drones=moving,
            predicted_duration_s=duration
        )

        def expected_position(drone_id, t):

            item = trajectories[drone_id]

            points = np.asarray(
                item["points"], dtype=float
            )

            return np.array([
                np.interp(
                    t, item["times"], points[:, 0]
                ),
                np.interp(
                    t, item["times"], points[:, 1]
                )
            ])

        def verify_health():

            if self.engine.phase != "EXPLORATION":
                raise RuntimeError("MISSION_PHASE_CHANGED")

            if controller.health_signature(
                controller.get_drones()
            ) != health:

                raise RuntimeError("SWARM_HEALTH_CHANGED")

            for d, state in self.engine.sim.states.items():

                if d in self.isolated:
                    if not state.failed:
                        raise RuntimeError(
                            f"D{d:02d}: ISOLATED_DRONE_RETURNED"
                        )
                    continue

                if (
                    state.failed
                    or not state.armed
                    or state.landing
                    or not self.engine.sim.agents[d].connected
                    or state.battery < 30
                    or abs(
                        state.altitude
                        - trajectories[d]["altitude"]
                    ) > 1e-6
                ):
                    raise RuntimeError(
                        f"D{d:02d}: FLIGHT_STATE_CHANGED"
                    )

        try:

            verify_health()

            while elapsed < duration-1e-9:

                verify_health()

                self.engine.require_safe()

                # Stop exactly at the next waypoint,
                # departure or arrival event.

                future_events = [
                    t
                    for item in trajectories.values()
                    for t in item["times"]
                    if t > elapsed+1e-9
                ]

                next_time = min(
                    elapsed+self.max_step,
                    duration,
                    min(future_events, default=duration)
                )

                dt = next_time-elapsed

                before = {
                    d: self.position(d)
                    for d in trajectories
                }

                after = {
                    d: expected_position(d, next_time)
                    for d in trajectories
                }

                for d in trajectories:

                    error = float(np.linalg.norm(
                        before[d]
                        - expected_position(d, elapsed)
                    ))

                    maximum_error = max(
                        maximum_error, error
                    )

                    if error > 1e-6:
                        raise RuntimeError(
                            f"D{d:02d}: TRACKING_ERROR"
                        )

                    distance = float(np.linalg.norm(
                        after[d]-before[d]
                    ))

                    if distance > self.speed*dt+1e-8:
                        raise RuntimeError(
                            "TRAJECTORY_SPEED_VIOLATION"
                        )

                    if distance > 1e-9:

                        if d not in moving:
                            raise RuntimeError(
                                "UNAUTHORIZED_MOVEMENT"
                            )

                        self.check_segment(
                            d, before[d], after[d]
                        )

                # Continuous pairwise separation
                # over the entire upcoming step.

                for first, second in combinations(
                    sorted(trajectories), 2
                ):

                    distance = self.segment_distance(
                        before[first], after[first],
                        before[second], after[second]
                    )

                    if distance < self.engine.minimum_separation:
                        self.record(
                            "PREDICTED_CONFLICT_DIAGNOSTICS",
                            drone_1=first,
                            drone_2=second,
                            predicted_separation_m=float(distance),
                            required_separation_m=float(
                                self.engine.minimum_separation
                            ),
                            scheduled_minimum_m=float(
                                schedule["minimum_separation_m"]
                            ),
                            elapsed_s=float(elapsed),
                            step_s=float(dt),
                            drone_1_start=before[first].tolist(),
                            drone_1_end=after[first].tolist(),
                            drone_2_start=before[second].tolist(),
                            drone_2_end=after[second].tolist()
                        )

                        print(
                            f"TRAJECTORY CONFLICT: "
                            f"D{first:02d} / D{second:02d} | "
                            f"Predicted={distance:.9f}m | "
                            f"Required={self.engine.minimum_separation}m | "
                            f"Scheduled={schedule['minimum_separation_m']}m",
                            flush=True
                        )

                        raise RuntimeError(
                            "PREDICTED_SEPARATION_VIOLATION"
                        )

                runtime_result = self.runtime_monitor.evaluate(
                    {
                        d: expected_position(d, elapsed)
                        for d in trajectories
                    },
                    after,
                    moving,
                    dt
                )

                if not runtime_result["approved"]:

                    raise RuntimeError(
                        runtime_result["reason"]
                    )

                # Issue commands only after every
                # drone has passed the safety checks.

                for d in trajectories:

                    if d in moving:

                        self.engine.sim.goto(
                            d,
                            float(after[d][0]),
                            float(after[d][1]),
                            trajectories[d]["altitude"]
                        )

                    elif d not in self.isolated:
                        self.engine.sim.hold(d)

                self.engine.step(dt)

                elapsed = next_time
                steps += 1

                self.stats["simulation_steps"] += 1

                verify_health()

                actual = {
                    d: self.position(d)
                    for d in trajectories
                }

                for d in trajectories:

                    error = float(np.linalg.norm(
                        actual[d]-after[d]
                    ))

                    maximum_error = max(
                        maximum_error, error
                    )

                    if error > 1e-6:
                        raise RuntimeError(
                            f"D{d:02d}: EXECUTION_TRACKING_ERROR"
                        )

                    if d in moving:

                        distance = float(np.linalg.norm(
                            actual[d]-before[d]
                        ))

                        travelled[d] += distance

                        self.stats[
                            "distance_travelled_m"
                        ] += distance

                for first, second in combinations(
                    sorted(trajectories), 2
                ):

                    minimum = min(
                        minimum,
                        self.segment_distance(
                            before[first], actual[first],
                            before[second], actual[second]
                        )
                    )

                if minimum < self.engine.minimum_separation:
                    raise RuntimeError(
                        "MEASURED_SEPARATION_VIOLATION"
                    )

                for d in moving:

                    if (
                        d not in completed
                        and elapsed+1e-9
                        >= trajectories[d]["duration"]
                    ):

                        completed.append(d)

                        self.stats["completed_tasks"] += 1

                        self.record(
                            "EXPLORATION_TASK_COMPLETED",
                            drone_id=d,
                            plan_id=plan["plan_id"],
                            allocation_id=allocation_id,
                            distance_m=travelled[d]
                        )

            self.stop_all()

            self.stats["completed_schedules"] += 1

            status = "EXECUTION_COMPLETED"
            reason = None

            self.record(
                "AUTONOMOUS_EXECUTION_COMPLETED",
                completed_drones=completed,
                minimum_separation_m=minimum
            )

        except Exception as error:

            if not self.runtime_monitor.latched:

                self.runtime_monitor.emergency_hold(
                    str(error)
                )

            self.stop_all()

            self.stats["interrupted_schedules"] += 1

            status = "EXECUTION_INTERRUPTED"
            reason = str(error)

            self.record(
                "AUTONOMOUS_EXECUTION_INTERRUPTED",
                reason=reason,
                completed_drones=completed
            )

        finally:

            self.running = False

        return {
            "status": status,
            "reason": reason,
            "plan_id": plan["plan_id"],
            "allocation_id": allocation_id,
            "scheduled_drones": moving,
            "actual_assignments": actual_assignments,
            "completed_drones": sorted(completed),
            "deferred_routes": schedule["deferred_routes"],
            "initial_positions": initial_positions,
            "final_positions": {
                d: self.position(d).tolist()
                for d in trajectories
            },
            "distance_per_drone_m": travelled,
            "total_distance_m": sum(travelled.values()),
            "predicted_duration_s": duration,
            "actual_duration_s":
                self.engine.sim.simulation_time-started,
            "predicted_minimum_separation_m":
                schedule["minimum_separation_m"],
            "measured_minimum_separation_m": minimum,
            "maximum_tracking_error_m": maximum_error,
            "simulation_steps": steps,
            "new_scans":
                len(self.engine.scan_reports)-initial_scans,
            "schedule": schedule,
            "allocation_diagnostics": allocation_diagnostics
        }

    def metrics(self):

        return {
            **self.stats,
            "feasibility_allocation":
                self.feasibility_allocator.metrics(),
            "runtime_safety":
                self.runtime_monitor.metrics()
        }
