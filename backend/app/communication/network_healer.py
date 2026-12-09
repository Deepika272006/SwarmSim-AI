"""Stage 7.8: reconnect a split mesh by flying a support drone as a relay.

Runs only with an approver. Movement goes through the mission's own runtime
safety monitor, so a violation latches the mission.
"""
import math

import numpy as np

from backend.app.communication.relay_planner import RelayPlanner
from backend.app.communication.relay_trajectory import (
    RelayTrajectoryValidator
)


class NetworkHealer:

    # Explorers keep exploring; only support drones may become relays.
    DONOR_ROLES = ("RELAY", "RESERVE", "RESPONDER", "GUARDIAN")

    def __init__(self, engine, approve=None, max_moves=3, sync_limit=30.0):
        self.engine = engine
        self.approve = approve
        self.max_moves = max_moves
        self.sync_limit = sync_limit
        self.planner = RelayPlanner(
            minimum_separation=engine.minimum_separation
        )
        self.validator = RelayTrajectoryValidator(engine.minimum_separation)
        self.history = []

    def partitions(self):
        self.engine.mesh.update(self.engine.sim.states)
        return self.engine.mesh.partitions()

    def completeness(self):
        return self.engine.gossip.metrics()[
            "observation_completeness_percent"
        ]

    def choose(self, executor, used):
        """Best relay move that is also clear of peers and obstacles."""
        engine = self.engine
        eligible = {
            d for d, agent in engine.sim.agents.items()
            if agent.role in self.DONOR_ROLES
            and agent.connected
            and d not in used
            and d not in executor.isolated
        }
        plan = self.planner.plan(
            engine.sim.states,
            workloads=engine.role_controller.workloads,
            eligible_ids=eligible
        )

        if plan["status"] != "RELAY_PLAN_FOUND":
            return None, plan["status"]

        rejected = []

        for candidate in [plan["selected_relay"]] + plan["alternatives"]:
            d, target = candidate["drone_id"], candidate["target"]

            if not self.validator.validate(
                d, target, engine.sim.states
            )["approved"]:
                rejected.append("SEPARATION")
                continue

            state = engine.sim.states[d]

            try:
                executor.check_segment(
                    d,
                    np.array([state.north, state.east]),
                    np.array([target["north"], target["east"]])
                )
            except RuntimeError as error:
                rejected.append(str(error))
                continue

            return candidate, None

        return None, "NO_SAFE_RELAY_PATH: " + "; ".join(rejected)

    def fly(self, executor, d, target):
        engine = self.engine
        monitor = executor.runtime_monitor
        state = engine.sim.states[d]
        start = np.array([state.north, state.east])
        end = np.array([target["north"], target["east"]])
        altitude = state.altitude
        steps = math.ceil(
            np.linalg.norm(end - start) / (engine.sim.horizontal_speed * 0.1)
        )
        normal_roles = monitor.movable_roles
        monitor.movable_roles = ("RELAY",)

        try:
            for index in range(1, steps + 1):
                now = {
                    i: np.array([s.north, s.east])
                    for i, s in engine.sim.states.items()
                }
                after = dict(now)
                after[d] = start + (end - start) * index / steps

                if not monitor.evaluate(now, after, [d], 0.1)["approved"]:
                    return False

                engine.sim.goto(
                    d, float(after[d][0]), float(after[d][1]), altitude
                )
                engine.step(0.1)

            engine.sim.hold(d)
            return True

        except Exception as error:
            monitor.emergency_hold(str(error))
            return False

        finally:
            monitor.movable_roles = normal_roles

    def heal(self, executor):
        engine = self.engine

        if (
            self.approve is None
            or engine.phase != "EXPLORATION"
            or executor.runtime_monitor.latched
            or len(self.partitions()) < 2
        ):
            return None

        started = engine.sim.simulation_time
        report = {
            "partitions_before": self.partitions(),
            "completeness_before_percent": self.completeness(),
            "moves": [],
            "stopped_because": None,
        }
        used = set()

        while len(self.partitions()) > 1 and len(used) < self.max_moves:
            candidate, reason = self.choose(executor, used)

            if candidate is None:
                report["stopped_because"] = reason
                break

            d = candidate["drone_id"]
            proposal = {
                "drone_id": d,
                "previous_role": engine.sim.agents[d].role,
                "target": candidate["target"],
                "distance_m": candidate["travel_distance_m"],
                "partitions": self.partitions(),
            }

            if not self.approve(dict(proposal)):
                report["stopped_because"] = "NOT_APPROVED"
                break

            engine.role_controller.manager.switch_role(
                d, "RELAY", "NETWORK_HEALING"
            )
            engine.role_controller.publish_roles()
            used.add(d)

            ok = self.fly(executor, d, candidate["target"])
            report["moves"].append({**proposal, "arrived": ok})
            engine.record("RELAY_MOVE_FINISHED", **report["moves"][-1])

            if not ok:
                report["stopped_because"] = "SAFETY_STOP"
                break

        report["partitions_after"] = self.partitions()
        report["relay_time_s"] = engine.sim.simulation_time - started

        # Hold while gossip carries the maps across the repaired links.
        if report["moves"] and not executor.runtime_monitor.latched:
            wait = engine.sim.simulation_time
            while (
                engine.sim.simulation_time - wait < self.sync_limit
                and self.completeness() < 99.9
            ):
                engine.step(0.1)
            report["sync_wait_s"] = engine.sim.simulation_time - wait

        report["completeness_after_percent"] = self.completeness()
        self.history.append(report)
        engine.record("NETWORK_HEALING_FINISHED", **report)
        return report
