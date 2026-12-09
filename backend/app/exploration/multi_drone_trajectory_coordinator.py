import math
import numpy as np

from itertools import combinations

from backend.app.exploration.trajectory_scheduler import (
    TrajectoryScheduler
)

from backend.app.exploration.continuous_route_validator import (
    ContinuousRouteValidator
)


class MultiDroneTrajectoryCoordinator:

    def __init__(
        self,
        speed=2.0,
        minimum_separation=5.0,
        target_spacing=8.0,
        delay_step=0.5,
        max_delay=30.0
    ):

        values = (
            speed,
            minimum_separation,
            target_spacing,
            delay_step,
            max_delay
        )

        if not all(
            math.isfinite(v) and v > 0
            for v in values
        ):
            raise ValueError("Invalid parameters")

        if target_spacing < minimum_separation:
            raise ValueError("Invalid target spacing")

        self.speed = speed
        self.minimum_separation = minimum_separation
        self.target_spacing = target_spacing

        self.scheduler = TrajectoryScheduler(
            speed=speed,
            min_separation=minimum_separation,
            delay_step=delay_step,
            max_delay=max_delay
        )

        self.validator = ContinuousRouteValidator()

        self.stats = {
            "coordination_cycles": 0,
            "approved_schedules": 0,
            "rejected_schedules": 0,
            "deferred_routes": 0,
            "scheduled_routes": 0
        }

    def build_trajectory(self, drone, route=None):

        points = [
            (drone["north"], drone["east"])
        ]

        if route is not None:

            for waypoint in route["waypoints"]:

                point = (
                    waypoint["north"],
                    waypoint["east"]
                )

                if math.dist(
                    points[-1], point
                ) > 1e-9:

                    points.append(point)

        points = np.asarray(
            points, dtype=float
        )

        if not np.isfinite(points).all():
            raise ValueError("Invalid trajectory")

        distances = np.linalg.norm(
            np.diff(points, axis=0),
            axis=1
        )

        times = np.concatenate((
            [0.0],
            np.cumsum(distances/self.speed)
        ))

        return {
            "points": points,
            "times": times,
            "duration": float(times[-1])
        }

    def reject(self, reason, **details):

        self.stats["rejected_schedules"] += 1

        return {
            "status": "SCHEDULE_REJECTED",
            "reason": reason,
            "execution_approved": False,
            "scheduled_drones": [],
            **details
        }

    def coordinate(self, engine, routes):

        self.stats["coordination_cycles"] += 1

        if engine.phase != "EXPLORATION":

            return self.reject(
                "INVALID_MISSION_PHASE"
            )

        if abs(
            engine.sim.horizontal_speed-self.speed
        ) > 1e-9:

            return self.reject(
                "SIMULATOR_SPEED_MISMATCH"
            )

        drones = {
            d["drone_id"]: d
            for d in
            engine.exploration_controller.get_drones()
        }

        if set(drones) != set(engine.sim.states):

            return self.reject(
                "INCOMPLETE_SWARM_STATE"
            )

        # Every drone must begin in a stationary state.

        for drone_id, state in engine.sim.states.items():

            values = (
                state.north,
                state.east,
                state.altitude,
                state.target_north,
                state.target_east,
                state.target_altitude
            )

            if not all(
                math.isfinite(v) for v in values
            ):

                return self.reject(
                    "INVALID_SWARM_POSITION"
                )

            if not state.failed:

                if (
                    math.hypot(
                        state.north-state.target_north,
                        state.east-state.target_east
                    ) > 1e-6
                    or abs(
                        state.altitude-state.target_altitude
                    ) > 1e-6
                    or state.landing
                ):

                    return self.reject(
                        "SWARM_NOT_STATIONARY",
                        drone_id=drone_id
                    )

        stationary = {
            d: self.build_trajectory(drone)
            for d, drone in drones.items()
        }

        initial = self.scheduler.evaluate(
            stationary,
            {d: 0.0 for d in stationary}
        )

        if initial["conflicts"]:

            return self.reject(
                "UNSAFE_INITIAL_SEPARATION",
                pair_results=initial["results"]
            )

        active = {}
        deferred = {}

        seen = set()

        # Revalidate every route against its current
        # independent local map.

        for route in routes:

            drone_id = route["drone_id"]

            if drone_id not in drones:

                return self.reject(
                    "UNKNOWN_DRONE"
                )

            if drone_id in seen:

                return self.reject(
                    "DUPLICATE_DRONE_ROUTE"
                )

            seen.add(drone_id)

            drone = drones[drone_id]

            if drone["role"] not in (
                "SCOUT", "MAPPER"
            ):

                deferred[drone_id] = (
                    "PROTECTED_MISSION_ROLE"
                )

                continue

            validation = self.validator.validate(
                engine.maps[drone_id],
                drone,
                route,
                engine.environment
            )

            if validation["status"] != (
                "CLEARANCE_PASSED"
            ):

                deferred[drone_id] = (
                    validation["reason"]
                )

                continue

            trajectory = self.build_trajectory(
                drone, route
            )

            if trajectory["duration"] <= 0:

                deferred[drone_id] = (
                    "NO_MOVEMENT_REQUIRED"
                )

                continue

            active[drone_id] = trajectory

        initial_active = len(active)

        attempts = 0
        initial_conflicts = None

        while active:

            attempts += 1

            # Enforce destination spacing after
            # frontier observation positions shift.

            destination_conflict = None

            for first, second in combinations(
                sorted(active), 2
            ):

                distance = math.dist(
                    active[first]["points"][-1],
                    active[second]["points"][-1]
                )

                if distance < self.target_spacing:

                    destination_conflict = second
                    break

            if destination_conflict is not None:

                deferred[destination_conflict] = (
                    "DESTINATION_SPACING_CONFLICT"
                )

                del active[destination_conflict]

                continue

            # Include all drones, even those whose
            # routes were rejected or deferred.

            trajectories = {
                **stationary,
                **active
            }

            schedule = self.scheduler.schedule(
                trajectories
            )

            if initial_conflicts is None:

                initial_conflicts = (
                    schedule["initial_conflicts"]
                )

            if schedule["status"] == (
                "SCHEDULE_APPROVED"
            ):

                final = self.scheduler.evaluate(
                    trajectories,
                    schedule["delays"]
                )

                if final["conflicts"]:

                    return self.reject(
                        "FINAL_PAIR_VALIDATION_FAILED"
                    )

                serialized = {}

                for d, trajectory in (
                    final["scheduled"].items()
                ):

                    serialized[d] = {
                        "points":
                            trajectory["points"].tolist(),
                        "times":
                            trajectory["times"].tolist(),
                        "duration":
                            trajectory["duration"],
                        "altitude":
                            drones[d]["altitude"],
                        "moving": d in active
                    }

                self.stats[
                    "approved_schedules"
                ] += 1

                self.stats[
                    "scheduled_routes"
                ] += len(active)

                self.stats[
                    "deferred_routes"
                ] += len(deferred)

                return {
                    "status": "SCHEDULE_APPROVED",
                    "scheduled_drones": sorted(active),
                    "stationary_drones": sorted(
                        set(drones)-set(active)
                    ),
                    "deferred_routes": deferred,
                    "initial_valid_routes": initial_active,
                    "initial_conflicts": initial_conflicts,
                    "remaining_conflicts": 0,
                    "minimum_separation_m":
                        final["minimum_separation_m"],
                    "pair_results": final["results"],
                    "pairs_checked": len(
                        final["results"]
                    ),
                    "delays": schedule["delays"],
                    "trajectories": serialized,
                    "mission_duration_s":
                        schedule["mission_duration_s"],
                    "coordination_attempts": attempts,
                    "simulation_time_s":
                        engine.sim.simulation_time,
                    "continuous_coordination_verified":
                        True,
                    "execution_approved": False
                }

            # Defer the moving drone involved in
            # the greatest number of conflicts.

            counts = {d: 0 for d in active}

            for pair in schedule["pair_results"]:

                if not pair["conflict"]:
                    continue

                for d in (
                    pair["drone_1"],
                    pair["drone_2"]
                ):

                    if d in counts:
                        counts[d] += 1

            candidate = max(
                counts,
                key=lambda d: (counts[d], d)
            )

            if counts[candidate] == 0:

                return self.reject(
                    "UNRESOLVABLE_STATIONARY_CONFLICT"
                )

            deferred[candidate] = (
                "UNRESOLVED_TRAJECTORY_CONFLICT"
            )

            del active[candidate]

        self.stats["deferred_routes"] += len(deferred)

        return self.reject(
            "NO_FEASIBLE_MOVING_ROUTES",
            deferred_routes=deferred,
            stationary_drones=sorted(drones)
        )

    def metrics(self):

        return dict(self.stats)
