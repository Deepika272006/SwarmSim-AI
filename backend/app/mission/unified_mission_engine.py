import math

from backend.app.simulation.lightweight_simulator import (
    LightweightSimulator
)

from backend.app.mapping.virtual_environment import (
    VirtualEnvironment
)

from backend.app.communication.distributed_lidar import (
    DistributedLiDARMapper
)

from backend.app.communication.mesh_network import (
    MeshNetwork
)

from backend.app.communication.scheduled_network import (
    ScheduledNetwork
)

from backend.app.communication.gossip_sync import (
    GossipSynchronizer
)


from backend.app.swarm.role_integration import (
    RoleIntegration
)


from backend.app.mapping.continuous_distributed_mapper import (
    ContinuousDistributedMapper
)

from backend.app.communication.incremental_gossip import (
    IncrementalGossip
)


from copy import deepcopy

from backend.app.exploration.adaptive_exploration_controller import (
    AdaptiveExplorationController
)


class UnifiedMissionEngine:

    TRANSITIONS = {
        "IDLE": ["PREFLIGHT"],
        "PREFLIGHT": ["TAKEOFF", "ABORTED"],
        "TAKEOFF": ["MAPPING", "ABORTED"],
        "MAPPING": ["EXPLORATION", "LANDING", "ABORTED"],
        "EXPLORATION": ["RECOVERY", "LANDING", "ABORTED"],
        "RECOVERY": ["EXPLORATION", "LANDING", "ABORTED"],
        "LANDING": ["COMPLETED", "ABORTED"],
        "COMPLETED": [],
        "ABORTED": []
    }

    def __init__(
        self,
        converter,
        reference_altitude,
        mission_altitude=10.0,
        minimum_separation=5.0,
        continuous_mode=False,
        autonomous_exploration=False,
        exploration_replan_interval=5.0,
        environment=None
    ):

        if (
            not math.isfinite(mission_altitude)
            or not 5 <= mission_altitude <= 50
        ):
            raise ValueError("Invalid mission altitude")

        if (
            not math.isfinite(minimum_separation)
            or minimum_separation <= 0
        ):
            raise ValueError("Invalid minimum separation")

        self.mission_altitude = mission_altitude

        self.minimum_separation = minimum_separation

        self.sim = LightweightSimulator(
            converter,
            reference_altitude
        )

        self.environment = environment if environment is not None else VirtualEnvironment()

        self.mesh = MeshNetwork(15.0)

        self.mesh.update(self.sim.states)

        self.network = ScheduledNetwork(
            self.mesh,
            seed=42,
            loss_factor=0.15,
            max_retries=3
        )

        self.mappers = {
            drone_id: DistributedLiDARMapper(
                drone_id,
                self.environment
            )
            for drone_id in self.sim.states
        }

        self.maps = {
            drone_id: mapper.local_map
            for drone_id, mapper in self.mappers.items()
        }

        if type(continuous_mode) is not bool:

            raise ValueError("Invalid continuous mode")

        if type(autonomous_exploration) is not bool:
            raise ValueError("Invalid autonomous exploration mode")

        if autonomous_exploration and not continuous_mode:
            raise ValueError(
                "Autonomous exploration requires continuous mode"
            )

        self.autonomous_exploration = autonomous_exploration

        self.continuous_mode = continuous_mode

        self.continuous_mapper = None

        if self.continuous_mode:

            self.continuous_mapper = (
                ContinuousDistributedMapper(
                    self.sim,
                    self.mappers,
                    movement_threshold=2.0,
                    scan_interval=1.0
                )
            )

            self.gossip = IncrementalGossip(
                self.maps,
                self.mesh,
                self.network,
                batch_size=250,
                advertisement_interval=2.0,
                dispatch_budget=20
            )

        else:

            self.gossip = GossipSynchronizer(
                self.maps,
                self.mesh,
                self.network,
                batch_size=250
            )

        self.role_controller = RoleIntegration(
            self.sim,
            self.mesh
        )

        self.phase = "IDLE"

        self.events = []

        self.minimum_observed_separation = (
            self.sim.minimum_separation()
        )

        self.scan_reports = []

        self.exploration_controller = None

        if self.autonomous_exploration:

            self.exploration_controller = (
                AdaptiveExplorationController(
                    self,
                    replan_interval=exploration_replan_interval
                )
            )

        self.record(
            "ENGINE_INITIALIZED",
            drone_count=len(self.sim.states)
        )

    def record(self, event, **details):

        entry = {
            "event": event,
            "phase": self.phase,
            "simulation_time_s":
                self.sim.simulation_time,
            "network_time_s":
                self.network.clock,
            "details": details
        }

        self.events.append(entry)

        return entry

    def transition(self, phase):

        if phase not in self.TRANSITIONS[self.phase]:

            raise RuntimeError(
                f"Invalid transition: "
                f"{self.phase} -> {phase}"
            )

        previous = self.phase

        self.phase = phase

        self.record(
            "PHASE_CHANGED",
            previous=previous,
            current=phase
        )

        if (
            self.autonomous_exploration
            and phase not in (
                "EXPLORATION",
                "RECOVERY"
            )
        ):

            self.update_exploration()

    def safety_check(self):

        reasons = []

        for drone_id, state in self.sim.states.items():

            values = (
                state.north,
                state.east,
                state.altitude,
                state.battery
            )

            if not all(
                math.isfinite(v) for v in values
            ):

                reasons.append(
                    f"D{drone_id:02d}: INVALID_STATE"
                )

                continue

            if not -20 <= state.north <= 100:

                reasons.append(
                    f"D{drone_id:02d}: NORTH_GEOFENCE"
                )

            if not 0 <= state.east <= 150:

                reasons.append(
                    f"D{drone_id:02d}: EAST_GEOFENCE"
                )

            if not -0.01 <= state.altitude <= 50:

                reasons.append(
                    f"D{drone_id:02d}: ALTITUDE_LIMIT"
                )

            if not 0 <= state.battery <= 100:

                reasons.append(
                    f"D{drone_id:02d}: INVALID_BATTERY"
                )

            if self.environment.is_occupied(
                state.north,
                state.east
            ):

                reasons.append(
                    f"D{drone_id:02d}: OBSTACLE_POSITION"
                )

        separation = self.sim.minimum_separation()

        if not math.isfinite(separation):

            reasons.append(
                "INVALID_SEPARATION"
            )

        else:

            self.minimum_observed_separation = min(
                self.minimum_observed_separation,
                separation
            )

            if separation < self.minimum_separation:

                reasons.append(
                    "MINIMUM_SEPARATION_VIOLATION"
                )

        return {
            "approved": not reasons,
            "reasons": reasons,
            "minimum_separation_m": separation
        }

    def require_safe(self):

        result = self.safety_check()

        if not result["approved"]:

            self.record(
                "SAFETY_REJECTED",
                reasons=result["reasons"]
            )

            raise RuntimeError(
                "; ".join(result["reasons"])
            )

        return result

    def preflight(self):

        self.transition("PREFLIGHT")

        self.require_safe()

        for drone_id, state in self.sim.states.items():

            if (
                state.failed
                or state.armed
                or abs(state.altitude) > 0.01
                or state.battery < 30
                or state.landing
            ):

                raise RuntimeError(
                    f"D{drone_id:02d}: PREFLIGHT_FAILED"
                )

        self.record(
            "PREFLIGHT_APPROVED",
            drone_count=len(self.sim.states)
        )

    def step(self, dt=0.1):

        self.require_safe()

        self.sim.step(dt)

        self.require_safe()

        self.mesh.update(self.sim.states)

        if self.continuous_mode:

            self.network.advance(
                self.sim.simulation_time
            )

        else:

            self.network.advance(
                max(
                    self.network.clock,
                    self.sim.simulation_time
                )
            )

        self.evaluate_roles()

        if self.continuous_mode:

            self.update_continuous_systems()

        if self.autonomous_exploration:

            self.update_exploration()

    def update_exploration(self):

        if not self.autonomous_exploration:
            return None

        result = self.exploration_controller.tick()

        if result["status"] == "PLAN_UPDATED":

            plan = result["plan"]

            self.record(
                "EXPLORATION_PLAN_UPDATED",
                plan_id=plan["plan_id"],
                reason=plan["reason"],
                assignments=deepcopy(
                    plan["allocation"]["assignments"]
                ),
                eligible_drones=list(
                    plan["allocation"]["eligible_drones"]
                )
            )

        return result

    def get_exploration_plan(self):

        if not self.autonomous_exploration:
            return None

        if self.phase not in (
            "EXPLORATION",
            "RECOVERY"
        ):
            return None

        return deepcopy(
            self.exploration_controller.current_plan
        )

    def update_continuous_systems(self):

        mapping_active = self.phase in (
            "MAPPING",
            "EXPLORATION",
            "RECOVERY"
        )

        if mapping_active:

            self.collect_continuous_scans()

        self.gossip.tick(
            self.sim.simulation_time,
            allow_advertisement=mapping_active
        )

    def collect_continuous_scans(self):

        self.require_safe()

        result = self.continuous_mapper.update()

        reports = result["reports"]

        self.scan_reports.extend(reports)

        for report in reports:

            self.record(
                "CONTINUOUS_SCAN_COMPLETED",
                drone_id=report["drone_id"],
                scan_id=report["scan_id"],
                rays=report["ray_count"],
                observations=report["new_observations"]
            )

        return reports

    def evaluate_roles(self):

        events = self.role_controller.evaluate()

        for event in events:

            self.record(
                event["event"],
                **event["details"]
            )

        return events

    def wait_until(
        self,
        condition,
        timeout=60.0,
        dt=0.1
    ):

        started = self.sim.simulation_time

        while not condition():

            elapsed = (
                self.sim.simulation_time - started
            )

            if elapsed >= timeout:

                raise TimeoutError(
                    "Mission phase timed out"
                )

            self.step(dt)

        self.require_safe()

    def takeoff(self):

        if self.phase != "PREFLIGHT":

            raise RuntimeError(
                "Preflight required"
            )

        self.require_safe()

        self.transition("TAKEOFF")

        for drone_id in self.sim.states:

            self.sim.arm(drone_id)

            self.sim.takeoff(
                drone_id,
                self.mission_altitude
            )

        self.wait_until(
            lambda: all(
                state.armed
                and not state.failed
                and abs(
                    state.altitude
                    - self.mission_altitude
                ) <= 0.001
                for state in self.sim.states.values()
            ),
            timeout=60
        )

        self.record(
            "SWARM_TAKEOFF_COMPLETED",
            altitude=self.mission_altitude
        )

        self.transition("MAPPING")

    def scan_swarm(self):

        if self.phase not in (
            "MAPPING",
            "EXPLORATION"
        ):

            raise RuntimeError(
                "Mapping phase required"
            )

        self.require_safe()

        if self.continuous_mode:

            return self.collect_continuous_scans()

        reports = []

        for drone_id, state in self.sim.states.items():

            if state.failed:
                continue

            if not state.armed or state.altitude < 5:

                raise RuntimeError(
                    "Drone not ready for airborne scan"
                )

            report = self.mappers[drone_id].scan(
                state.north,
                state.east
            )

            reports.append(report)

        self.scan_reports.extend(reports)

        self.record(
            "SWARM_SCAN_COMPLETED",
            drones=len(reports),
            rays=sum(
                item["ray_count"]
                for item in reports
            ),
            observations=sum(
                item["new_observations"]
                for item in reports
            )
        )

        return reports

    def synchronize_maps(self, max_rounds=200):

        if self.phase not in (
            "MAPPING",
            "EXPLORATION",
            "RECOVERY"
        ):

            raise RuntimeError(
                "Synchronization unavailable"
            )

        self.require_safe()

        if self.continuous_mode:

            return self.synchronize_continuously(
                max_rounds
            )

        for _ in range(max_rounds):

            result = self.gossip.round()

            if result["converged"]:

                self.record(
                    "MAP_SYNCHRONIZATION_COMPLETED",
                    rounds=self.gossip.rounds,
                    observations=result[
                        "unique_online_observations"
                    ]
                )

                return result

        raise TimeoutError(
            "Map synchronization incomplete"
        )

    def synchronize_continuously(
        self,
        max_rounds=200
    ):

        if not self.continuous_mode:

            raise RuntimeError(
                "Continuous mode required"
            )

        if type(max_rounds) is not int or max_rounds <= 0:

            raise ValueError("Invalid synchronization limit")

        if self.phase not in (
            "MAPPING",
            "EXPLORATION",
            "RECOVERY"
        ):

            raise RuntimeError(
                "Synchronization unavailable"
            )

        self.require_safe()

        self.collect_continuous_scans()

        initial_round = self.gossip.rounds

        deadline = (
            self.sim.simulation_time
            + max_rounds * 4.0
        )

        while True:

            result = self.gossip.metrics()

            if (
                result["converged"]
                and result["unique_online_observations"] > 0
                and self.gossip.pending_gossip() == 0
            ):

                self.record(
                    "MAP_SYNCHRONIZATION_COMPLETED",
                    rounds=self.gossip.rounds,
                    observations=result[
                        "unique_online_observations"
                    ],
                    mode="CONTINUOUS"
                )

                return result

            if (
                self.gossip.rounds - initial_round
                >= max_rounds
                and self.gossip.pending_gossip() == 0
            ):

                break

            if self.sim.simulation_time >= deadline:

                break

            self.step(0.1)

        raise TimeoutError(
            "Continuous map synchronization incomplete"
        )

    def land(self, isolated=()):

        if self.phase not in (
            "MAPPING",
            "EXPLORATION",
            "RECOVERY"
        ):

            raise RuntimeError(
                "Invalid landing phase"
            )

        self.require_safe()

        isolated = set(isolated)

        if any(
            state.failed and drone_id not in isolated
            for drone_id, state in self.sim.states.items()
        ):

            raise RuntimeError(
                "Unavailable drone requires recovery"
            )

        self.transition("LANDING")

        down = [
            drone_id
            for drone_id, state in self.sim.states.items()
            if not state.failed
        ]

        for drone_id in down:

            self.sim.land(drone_id)

        self.wait_until(
            lambda: all(
                not self.sim.states[drone_id].armed
                and self.sim.states[drone_id].altitude <= 0.001
                for drone_id in down
            ),
            timeout=60
        )

        unrecovered = sorted(set(self.sim.states) - set(down))

        self.record(
            "PARTIAL_LANDING_COMPLETED" if unrecovered
            else "SWARM_LANDING_COMPLETED",
            unrecovered_drones=unrecovered
        )

        self.transition("COMPLETED")

    def abort(self, reason):

        if self.phase in (
            "COMPLETED",
            "ABORTED"
        ):

            return

        self.phase = "ABORTED"

        if self.autonomous_exploration:

            self.update_exploration()

        for drone_id, state in self.sim.states.items():

            if not state.failed:

                self.sim.hold(drone_id)

        self.record(
            "MISSION_ABORTED",
            reason=str(reason),
            landing_verified=False
        )

    def snapshot(self):

        return {
            "backend": "LIGHTWEIGHT_KINEMATIC",
            "autonomous_exploration":
                self.autonomous_exploration,
            "exploration": (
                self.exploration_controller.metrics()
                if self.autonomous_exploration
                else None
            ),
            "exploration_plan":
                self.get_exploration_plan(),
            "operating_mode": (
                "CONTINUOUS"
                if self.continuous_mode
                else "LEGACY"
            ),
            "continuous_mapping": (
                self.continuous_mapper.metrics()
                if self.continuous_mode
                else None
            ),
            "phase": self.phase,
            "simulation_time_s":
                self.sim.simulation_time,
            "network_time_s":
                self.network.clock,
            "minimum_observed_separation_m":
                self.minimum_observed_separation,
            "drones": self.sim.get_swarm_data(),
            "mesh": self.mesh.metrics(),
            "communication": self.network.metrics(),
            "gossip": self.gossip.metrics(),
            "roles": self.role_controller.metrics(),
            "maps": {
                drone_id: local_map.metrics()
                for drone_id, local_map
                in self.maps.items()
            },
            "events": list(self.events)
        }

    def run_mapping_mission(self):

        try:

            self.preflight()

            self.takeoff()

            self.scan_swarm()

            self.synchronize_maps()

            self.land()

            return self.snapshot()

        except Exception as error:

            self.abort(error)

            raise
