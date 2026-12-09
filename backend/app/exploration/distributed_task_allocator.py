import math

from collections import Counter


class DistributedTaskAllocator:

    EXPLORATION_ROLES = {
        "SCOUT",
        "MAPPER"
    }

    def __init__(
        self,
        target_spacing=8.0,
        minimum_separation=5.0,
        minimum_battery=30.0
    ):

        values = (
            target_spacing,
            minimum_separation,
            minimum_battery
        )

        if not all(
            math.isfinite(v)
            for v in values
        ):
            raise ValueError("Invalid allocation limits")

        if (
            minimum_separation <= 0
            or target_spacing < minimum_separation
            or not 0 <= minimum_battery <= 100
        ):
            raise ValueError("Invalid allocation limits")

        self.target_spacing = target_spacing

        self.minimum_separation = (
            minimum_separation
        )

        self.minimum_battery = minimum_battery

        self.stats = {
            "allocation_cycles": 0,
            "assignments_created": 0,
            "bids_evaluated": 0,
            "bids_rejected": 0
        }

    def eligibility_reason(self, drone):

        if drone["role"] not in self.EXPLORATION_ROLES:
            return "PROTECTED_ROLE"

        if drone.get("failed", False):
            return "DRONE_FAILED"

        if not drone.get("available", False):
            return "DRONE_UNAVAILABLE"

        if not drone.get("telemetry_fresh", False):
            return "STALE_TELEMETRY"

        if drone.get("stabilizing", False):
            return "RECOVERY_STABILIZATION"

        if not drone.get("armed", False):
            return "NOT_AIRBORNE"

        if not all(
            math.isfinite(drone[key])
            for key in (
                "north",
                "east",
                "altitude",
                "battery"
            )
        ):
            return "INVALID_STATE"

        if not 5 <= drone["altitude"] <= 50:
            return "INVALID_ALTITUDE"

        if not (
            self.minimum_battery
            <= drone["battery"]
            <= 100
        ):
            return "LOW_OR_INVALID_BATTERY"

        return None

    def distance(self, first, second):

        return math.hypot(
            first["north"] - second["north"],
            first["east"] - second["east"]
        )

    def allocate(self, drones, plans):

        self.stats["allocation_cycles"] += 1

        by_id = {
            drone["drone_id"]: drone
            for drone in drones
        }

        if len(by_id) != len(drones):
            raise ValueError("Duplicate drone identity")

        eligible = {}
        excluded = {}

        for drone_id, drone in sorted(
            by_id.items()
        ):

            if not all(
                math.isfinite(drone[key])
                for key in ("north", "east", "altitude")
            ):
                raise ValueError(
                    "Unsafe peer position"
                )

            reason = self.eligibility_reason(
                drone
            )

            if reason is None:

                eligible[drone_id] = drone

            else:

                excluded[drone_id] = reason

        bids = []
        rejected = Counter()

        for drone_id, drone in eligible.items():

            plan = plans.get(drone_id)

            if not plan:
                continue

            if plan["drone_id"] != drone_id:
                raise ValueError("Plan identity mismatch")

            if plan["status"] != "TARGETS_AVAILABLE":
                continue

            for target in plan["targets"]:

                if target["drone_id"] != drone_id:
                    raise ValueError("Bid identity mismatch")

                self.stats["bids_evaluated"] += 1

                values = (
                    target["north"],
                    target["east"],
                    target["utility"],
                    target["information_gain_bits"]
                )

                if not all(
                    math.isfinite(v)
                    for v in values
                ):

                    rejected["INVALID_BID"] += 1

                    continue

                if not (
                    0 <= target["utility"] <= 1
                    and target["information_gain_bits"] > 0
                ):

                    rejected["INVALID_UTILITY"] += 1

                    continue

                if not (
                    -20 <= target["north"] <= 100
                    and 0 <= target["east"] <= 150
                ):

                    rejected["OUTSIDE_GEOFENCE"] += 1

                    continue

                # Prevent targets from conflicting with
                # any other drone's current position.

                if any(
                    self.distance(target, peer)
                    < self.minimum_separation
                    for peer_id, peer in by_id.items()
                    if peer_id != drone_id
                ):

                    rejected["PEER_POSITION_CONFLICT"] += 1

                    continue

                bids.append({
                    **target,
                    "role": drone["role"],
                    "altitude": drone["altitude"]
                })

        bids.sort(
            key=lambda bid: (
                -bid["utility"],
                bid["drone_id"],
                bid["target_key"]
            )
        )

        assignments = []

        assigned_drones = set()
        assigned_targets = set()

        for bid in bids:

            drone_id = bid["drone_id"]
            target_key = bid["target_key"]

            if drone_id in assigned_drones:

                rejected["DRONE_ALREADY_ASSIGNED"] += 1

                continue

            if target_key in assigned_targets:

                rejected["TARGET_ALREADY_OWNED"] += 1

                continue

            if any(
                self.distance(bid, assignment)
                < self.target_spacing
                for assignment in assignments
            ):

                rejected["TARGET_SPACING_CONFLICT"] += 1

                continue

            assignments.append({
                **bid,
                "assignment_reason": (
                    "HIGHEST_AVAILABLE_UTILITY_WITH_"
                    "ROLE_AND_SPATIAL_CONSTRAINTS"
                )
            })

            assigned_drones.add(drone_id)

            assigned_targets.add(target_key)

        unassigned = sorted(
            set(eligible) - assigned_drones
        )

        self.stats["assignments_created"] += len(
            assignments
        )

        self.stats["bids_rejected"] += sum(
            rejected.values()
        )

        return {
            "status": (
                "TASKS_ALLOCATED"
                if assignments
                else "NO_FEASIBLE_ASSIGNMENTS"
            ),
            "assignments": assignments,
            "eligible_drones": sorted(eligible),
            "excluded_drones": excluded,
            "unassigned_eligible_drones": unassigned,
            "standby_drones": sorted(
                set(by_id) - assigned_drones
            ),
            "total_bids": len(bids),
            "total_utility": sum(
                a["utility"]
                for a in assignments
            ),
            "rejection_reasons": dict(rejected)
        }

    def metrics(self):

        return dict(self.stats)
