import math

from copy import deepcopy

from backend.app.communication.mesh_network import (
    MeshNetwork
)


class RelayPlanner:

    def __init__(
        self,
        communication_range=15.0,
        minimum_separation=5.0,
        minimum_battery=30.0
    ):

        self.communication_range = communication_range
        self.minimum_separation = minimum_separation
        self.minimum_battery = minimum_battery

    def distance(self, first, second):

        return math.dist(first, second)

    def position(self, state):

        return (
            state.north,
            state.east,
            state.altitude
        )

    def valid_position(
        self,
        drone_id,
        target,
        states
    ):

        north, east, altitude = target

        if not all(
            math.isfinite(v) for v in target
        ):
            return False

        if not -20 <= north <= 100:
            return False

        if not 0 <= east <= 150:
            return False

        if not 5 <= altitude <= 50:
            return False

        for other_id, state in states.items():

            if other_id == drone_id:
                continue

            distance = self.distance(
                target,
                self.position(state)
            )

            if distance < self.minimum_separation:
                return False

        return True

    def generate_targets(
        self,
        mesh,
        states
    ):

        partitions = mesh.partitions()

        targets = set()

        for i, first_group in enumerate(
            partitions
        ):

            for second_group in partitions[i + 1:]:

                for first in first_group:

                    for second in second_group:

                        a = self.position(states[first])
                        b = self.position(states[second])

                        midpoint = tuple(
                            (x + y) / 2
                            for x, y in zip(a, b)
                        )

                        north, east, altitude = midpoint

                        for dn, de in [
                            (0, 0),
                            (2, 0),
                            (-2, 0),
                            (0, 2),
                            (0, -2),
                            (2, 2),
                            (-2, -2),
                            (2, -2),
                            (-2, 2)
                        ]:

                            targets.add((
                                round(north + dn, 3),
                                round(east + de, 3),
                                round(max(5, altitude), 3)
                            ))

        return sorted(targets)

    def plan(
        self,
        states,
        workloads=None,
        eligible_ids=None
    ):

        workloads = workloads or {}

        mesh = MeshNetwork(
            self.communication_range
        )

        baseline = mesh.update(states)

        if baseline["online_drones"] < 2:

            return {
                "status": "INSUFFICIENT_DRONES",
                "baseline": baseline
            }

        if baseline["connected"]:

            return {
                "status": "NETWORK_ALREADY_CONNECTED",
                "baseline": baseline
            }

        targets = self.generate_targets(
            mesh,
            states
        )

        candidates = []

        evaluated = 0

        for drone_id, state in states.items():

            if state.failed:
                continue

            if eligible_ids is not None:

                if drone_id not in eligible_ids:
                    continue

            if not math.isfinite(state.battery):
                continue

            if state.battery < self.minimum_battery:
                continue

            if not state.armed or state.altitude < 5:
                continue

            workload = workloads.get(
                drone_id, 0
            )

            if not math.isfinite(workload):
                continue

            if workload < 0:
                continue

            for target in targets:

                if not self.valid_position(
                    drone_id,
                    target,
                    states
                ):
                    continue

                travel_distance = self.distance(
                    self.position(state),
                    target
                )

                if travel_distance < 0.1:
                    continue

                hypothetical = deepcopy(states)

                moved = hypothetical[drone_id]

                (
                    moved.north,
                    moved.east,
                    moved.altitude
                ) = target

                predicted_mesh = MeshNetwork(
                    self.communication_range
                )

                predicted = predicted_mesh.update(
                    hypothetical
                )

                evaluated += 1

                improvement = (
                    predicted["reachable_pairs"]
                    - baseline["reachable_pairs"]
                )

                if improvement <= 0:
                    continue

                if (
                    predicted["partition_count"]
                    > baseline["partition_count"]
                ):
                    continue

                # Preserve communication between
                # all previously connected peers,
                # excluding the relocating relay.

                preserved = True

                for group in baseline["partitions"]:

                    peers = [
                        peer for peer in group
                        if peer != drone_id
                    ]

                    for peer in peers[1:]:

                        if predicted_mesh.route(
                            peers[0], peer
                        ) is None:

                            preserved = False
                            break

                    if not preserved:
                        break

                if not preserved:
                    continue

                possible = baseline["possible_pairs"]

                connectivity_score = (
                    improvement / max(1, possible)
                )

                battery_score = (
                    min(state.battery, 100) / 100
                )

                distance_score = (
                    1 / (1 + travel_distance / 15)
                )

                workload_score = (
                    1 / (1 + workload)
                )

                score = (
                    0.55 * connectivity_score
                    + 0.20 * battery_score
                    + 0.15 * distance_score
                    + 0.10 * workload_score
                )

                candidates.append({
                    "drone_id": drone_id,
                    "target": {
                        "north": target[0],
                        "east": target[1],
                        "altitude": target[2]
                    },
                    "travel_distance_m": travel_distance,
                    "battery": state.battery,
                    "workload": workload,
                    "score": score,
                    "reachable_pair_gain": improvement,
                    "predicted_network": predicted
                })

        if not candidates:

            return {
                "status": "NO_FEASIBLE_RELAY",
                "baseline": baseline,
                "evaluated_candidates": evaluated
            }

        candidates.sort(
            key=lambda item: (
                -int(
                    item["predicted_network"]["connected"]
                ),
                -item["reachable_pair_gain"],
                -item["score"],
                item["travel_distance_m"],
                item["drone_id"]
            )
        )

        return {
            "status": "RELAY_PLAN_FOUND",
            "baseline": baseline,
            "evaluated_candidates": evaluated,
            "feasible_candidates": len(candidates),
            "selected_relay": candidates[0],
            "alternatives": candidates[1:6]
        }
