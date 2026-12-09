import math

from collections import Counter

from backend.app.exploration.distributed_safe_path_planner import (
    DistributedSafePathPlanner
)

from backend.app.exploration.continuous_route_validator import (
    ContinuousRouteValidator
)


class FeasibilityAwareAllocator:

    def __init__(
        self,
        engine,
        max_candidates_per_drone=10,
        max_feasible_per_drone=3
    ):

        if (
            type(max_candidates_per_drone) is not int
            or max_candidates_per_drone <= 0
        ):
            raise ValueError("Invalid candidate limit")

        if (
            type(max_feasible_per_drone) is not int
            or max_feasible_per_drone <= 0
        ):
            raise ValueError("Invalid feasible route limit")

        self.engine = engine

        self.max_candidates_per_drone = (
            max_candidates_per_drone
        )

        self.max_feasible_per_drone = (
            max_feasible_per_drone
        )

        self.planner = DistributedSafePathPlanner()

        self.validator = ContinuousRouteValidator()

        self.stats = {
            "allocation_cycles": 0,
            "candidates_evaluated": 0,
            "feasible_candidates": 0,
            "rejected_candidates": 0,
            "assignments_created": 0
        }

        self.rejections = Counter()

    def distance(self, a, b):

        return math.hypot(
            a["north"]-b["north"],
            a["east"]-b["east"]
        )

    def allocate(self, drones, plans):

        self.stats["allocation_cycles"] += 1

        controller = self.engine.exploration_controller

        minimum = self.engine.minimum_separation

        spacing = max(8.0, minimum)

        candidates = []

        rejected = Counter()

        diagnostics = []

        eligible = [
            d for d in drones
            if controller.allocator.eligibility_reason(d)
            is None
        ]

        def reject(drone_id, target, reason):

            rejected[reason] += 1

            diagnostics.append({
                "drone_id": drone_id,
                "target_key": target["target_key"],
                "status": "REJECTED",
                "reason": reason
            })

        for drone in eligible:

            d = drone["drone_id"]

            plan = plans.get(d, {})

            targets = sorted(
                plan.get("targets", []),
                key=lambda t: (
                    -t["utility"],
                    t["target_key"]
                )
            )

            feasible = 0

            for target in targets[
                :self.max_candidates_per_drone
            ]:

                if feasible >= self.max_feasible_per_drone:
                    break

                self.stats["candidates_evaluated"] += 1

                if not (
                    math.isfinite(target["utility"])
                    and 0 <= target["utility"] <= 1
                    and math.isfinite(
                        target["information_gain_bits"]
                    )
                    and target["information_gain_bits"] > 0
                ):

                    reject(d, target, "INVALID_UTILITY")
                    continue

                route = self.planner.plan(
                    self.engine.maps[d],
                    drone,
                    target
                )

                if route["status"] != "PATH_FOUND":

                    reject(
                        d, target, route["status"]
                    )

                    continue

                validation = self.validator.validate(
                    self.engine.maps[d],
                    drone,
                    route,
                    self.engine.environment
                )

                if validation["status"] != "CLEARANCE_PASSED":

                    reject(
                        d,
                        target,
                        validation["reason"]
                    )

                    continue

                destination = route[
                    "observation_position"
                ]

                if route["distance_m"] <= 1e-6:

                    reject(
                        d, target, "NO_MOVEMENT_REQUIRED"
                    )

                    continue

                if any(
                    self.distance(destination, peer)
                    < minimum
                    for peer in drones
                    if peer["drone_id"] != d
                ):

                    reject(
                        d,
                        target,
                        "OBSERVATION_PEER_CONFLICT"
                    )

                    continue

                # Balance information utility against
                # the actual safe route length.

                score = (
                    0.85 * target["utility"]
                    + 0.15 / (
                        1.0 + route["distance_m"]/20.0
                    )
                )

                candidates.append({
                    "drone_id": d,
                    "target": dict(target),
                    "route": route,
                    "destination": destination,
                    "score": score
                })

                feasible += 1

                self.stats["feasible_candidates"] += 1

                diagnostics.append({
                    "drone_id": d,
                    "target_key": target["target_key"],
                    "status": "FEASIBLE",
                    "distance_m": route["distance_m"],
                    "target_shift_m":
                        route["target_shift_m"],
                    "score": score
                })

        candidates.sort(
            key=lambda item: (
                -item["score"],
                item["drone_id"],
                item["target"]["target_key"]
            )
        )

        assignments = []
        routes = []

        assigned_drones = set()
        assigned_targets = set()

        destinations = []

        for candidate in candidates:

            d = candidate["drone_id"]

            target = candidate["target"]

            key = target["target_key"]

            if d in assigned_drones:
                continue

            if key in assigned_targets:
                continue

            if any(
                self.distance(
                    candidate["destination"],
                    destination
                ) < spacing
                for destination in destinations
            ):
                continue

            assignments.append({
                **target,
                "feasibility_score":
                    candidate["score"],
                "observation_position":
                    candidate["destination"],
                "route_distance_m":
                    candidate["route"]["distance_m"],
                "assignment_reason":
                    "FEASIBILITY_AWARE_ALLOCATION"
            })

            routes.append(candidate["route"])

            assigned_drones.add(d)
            assigned_targets.add(key)

            destinations.append(
                candidate["destination"]
            )

        self.stats["assignments_created"] += len(
            assignments
        )

        self.stats["rejected_candidates"] += sum(
            rejected.values()
        )

        self.rejections.update(rejected)

        return {
            "status": (
                "FEASIBLE_ASSIGNMENTS_FOUND"
                if assignments
                else "NO_FEASIBLE_ASSIGNMENTS"
            ),
            "assignments": assignments,
            "routes": routes,
            "eligible_drones": sorted(
                d["drone_id"] for d in eligible
            ),
            "assigned_drones":
                sorted(assigned_drones),
            "feasible_candidates": len(candidates),
            "rejection_reasons": dict(rejected),
            "diagnostics": diagnostics,
            "execution_approved": False
        }

    def metrics(self):

        return {
            **self.stats,
            "rejection_reasons":
                dict(self.rejections),
            "planner": self.planner.metrics(),
            "validator": self.validator.metrics()
        }
