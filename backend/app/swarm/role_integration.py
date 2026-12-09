import math

from backend.app.swarm.role_manager import (
    RoleManager
)

from backend.app.swarm.role_allocator import (
    RoleAllocator
)

from backend.app.swarm.role_reintegration import (
    RoleReintegration
)


class RoleIntegration:

    ROLE_TASKS = {
        "SCOUT": "EXPLORE",
        "MAPPER": "COLLECT_MAP",
        "RELAY": "MAINTAIN_CONNECTIVITY",
        "RESPONDER": "RESPOND_TO_TARGET",
        "GUARDIAN": "MONITOR_SAFETY",
        "RESERVE": "STANDBY"
    }

    def __init__(self, simulator, mesh):

        self.sim = simulator
        self.mesh = mesh

        self.manager = RoleManager()

        self.manager.initialize()

        if set(self.manager.roles) != set(self.sim.states):

            raise ValueError("Role and fleet mismatch")

        self.allocator = RoleAllocator(
            self.manager
        )

        self.reintegration = RoleReintegration(
            self.manager,
            stability_time=10.0
        )

        self.workloads = {
            drone_id: 0.0
            for drone_id in self.sim.states
        }

        self.events = []

        self.unresolved = {}

        self.recovery_count = 0

        self.reintegration_count = 0

        self.publish_roles()

        self.record(
            "ROLES_INITIALIZED",
            distribution=self.manager.get_distribution()
        )

    def record(self, event, **details):

        entry = {
            "event": event,
            "simulation_time_s":
                self.sim.simulation_time,
            "details": details
        }

        self.events.append(entry)

        return entry

    def set_workload(self, drone_id, workload):

        if drone_id not in self.workloads:

            raise ValueError("Unknown drone")

        if not math.isfinite(workload) or workload < 0:

            raise ValueError("Invalid workload")

        self.workloads[drone_id] = workload

    def publish_roles(self):

        pending = self.reintegration.replacements

        for drone_id, agent in self.sim.agents.items():

            role = self.manager.get_role(
                drone_id
            )

            agent.role = role

            state = self.sim.states[drone_id]

            if state.failed:

                agent.task = "UNAVAILABLE"

            elif drone_id in pending:

                agent.task = "RECOVERY_STABILIZATION"

            elif state.battery < 30:

                agent.task = "LOW_BATTERY"

            else:

                agent.task = self.ROLE_TASKS.get(
                    role,
                    "UNASSIGNED"
                )

    def candidates(self):

        self.mesh.update(self.sim.states)

        candidates = {}

        online_count = len(self.mesh.graph)

        for drone_id, state in self.sim.states.items():

            agent = self.sim.agents[drone_id]

            connected = (
                not state.failed
                and agent.connected
                and drone_id in self.mesh.graph
            )

            battery_valid = (
                math.isfinite(state.battery)
                and 0 <= state.battery <= 100
            )

            healthy = (
                connected
                and battery_valid
                and state.battery >= 30
            )

            neighbours = (
                self.mesh.neighbours(drone_id)
                if connected else []
            )

            connectivity = (
                len(neighbours)
                / max(1, online_count - 1)
            )

            # Identical virtual drone hardware.
            # Role-specific suitability is provisional.

            suitability = {
                "SCOUT": 0.9,
                "MAPPER": 0.9,
                "RELAY": 0.9,
                "RESPONDER": 0.9,
                "GUARDIAN": 0.9,
                "RESERVE": 1.0
            }

            candidates[drone_id] = {
                "health": (
                    "HEALTHY"
                    if healthy else "UNAVAILABLE"
                ),
                "battery": (
                    state.battery
                    if battery_valid else 0.0
                ),
                "telemetry_fresh": connected,
                "connectivity": connectivity,
                "suitability": suitability,
                "workload": self.workloads[drone_id]
            }

        return candidates

    def active_distribution(self, candidates=None):

        if candidates is None:

            candidates = self.candidates()

        eligible = {
            drone_id: candidate
            for drone_id, candidate
            in candidates.items()
            if drone_id not in
                self.reintegration.replacements
        }

        return self.allocator.active_distribution(
            eligible
        )

    def evaluate(self):

        candidates = self.candidates()

        new_events = []

        # Process returning drones using simulation time.

        restored = self.reintegration.evaluate(
            candidates,
            now=self.sim.simulation_time
        )

        for event in restored:

            self.reintegration_count += 1

            new_events.append(
                self.record(
                    "ROLE_REINTEGRATED",
                    original_drone=event[
                        "original_drone"
                    ],
                    replacement_drone=event[
                        "replacement_drone"
                    ],
                    restored_role=event[
                        "restored_role"
                    ],
                    stable_duration=event[
                        "stable_duration"
                    ]
                )
            )

        # Retry unavailable roles when a reserve
        # becomes eligible.

        for drone_id in sorted(self.sim.states):

            candidate = candidates[drone_id]

            if candidate["health"] == "HEALTHY":

                self.unresolved.pop(
                    drone_id,
                    None
                )

                continue

            if drone_id in self.reintegration.replacements:

                continue

            role = self.manager.get_role(
                drone_id
            )

            if role == "RESERVE":

                continue

            # Do not create nested replacement chains.

            replacement_ids = {
                record["replacement"]
                for record in
                self.reintegration.replacements.values()
            }

            if drone_id in replacement_ids:

                self.unresolved[drone_id] = role

                continue

            eligible = {
                candidate_id: details
                for candidate_id, details
                in candidates.items()
                if candidate_id not in
                    self.reintegration.replacements
            }

            result = self.allocator.replace_failed_role(
                drone_id,
                eligible
            )

            if result["status"] == "ROLE_RECOVERED":

                selected = result["selected"]

                replacement = selected["drone_id"]

                self.reintegration.register_replacement(
                    drone_id,
                    replacement,
                    role
                )

                self.recovery_count += 1

                self.unresolved.pop(
                    drone_id,
                    None
                )

                new_events.append(
                    self.record(
                        "ROLE_RECOVERED",
                        unavailable_drone=drone_id,
                        replacement_drone=replacement,
                        role=role,
                        utility_score=selected["score"],
                        rankings=result["rankings"]
                    )
                )

            else:

                if drone_id not in self.unresolved:

                    new_events.append(
                        self.record(
                            "ROLE_RECOVERY_DEFERRED",
                            unavailable_drone=drone_id,
                            role=role,
                            reason=result["status"]
                        )
                    )

                self.unresolved[drone_id] = role

        self.publish_roles()

        return new_events

    def metrics(self):

        candidates = self.candidates()

        active = self.active_distribution(
            candidates
        )

        deficits = {
            role: max(
                0,
                target - active[role]
            )
            for role, target
            in self.manager.ROLE_TARGETS.items()
        }

        return {
            "assigned_roles":
                self.manager.roles.copy(),

            "assigned_distribution":
                self.manager.get_distribution(),

            "active_distribution": active,

            "role_deficits": deficits,

            "healthy_drones": sum(
                candidate["health"] == "HEALTHY"
                for candidate in candidates.values()
            ),

            "role_recoveries":
                self.recovery_count,

            "role_reintegrations":
                self.reintegration_count,

            "pending_reintegrations": {
                drone_id: record.copy()
                for drone_id, record in
                self.reintegration.replacements.items()
            },

            "unresolved_roles":
                self.unresolved.copy(),

            "workloads":
                self.workloads.copy(),

            "events": list(self.events)
        }
