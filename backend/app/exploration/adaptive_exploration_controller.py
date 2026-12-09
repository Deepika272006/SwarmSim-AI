import math

from copy import deepcopy

from backend.app.exploration.autonomous_target_generator import (
    AutonomousTargetGenerator
)

from backend.app.exploration.distributed_task_allocator import (
    DistributedTaskAllocator
)


class AdaptiveExplorationController:

    ACTIVE_PHASES = {
        "EXPLORATION",
        "RECOVERY"
    }

    def __init__(
        self,
        engine,
        replan_interval=5.0
    ):

        if not engine.continuous_mode:
            raise ValueError(
                "Continuous mission mode required"
            )

        if (
            not math.isfinite(replan_interval)
            or replan_interval <= 0
        ):
            raise ValueError(
                "Invalid replanning interval"
            )

        self.engine = engine

        self.replan_interval = replan_interval

        self.generator = AutonomousTargetGenerator()

        self.allocator = DistributedTaskAllocator(
            minimum_separation=engine.minimum_separation,
            target_spacing=max(
                8.0,
                engine.minimum_separation
            )
        )

        self.last_plan_time = None
        self.last_health_signature = None
        self.last_map_signature = None
        self.last_tick_time = None

        self.current_plan = None
        self.events = []

        self.stats = {
            "ticks": 0,
            "planning_cycles": 0,
            "initial_plans": 0,
            "health_replans": 0,
            "map_replans": 0,
            "interval_skips": 0,
            "unchanged_skips": 0,
            "inactive_ticks": 0
        }

    def get_drones(self):

        drones = []

        for drone_id, state in sorted(
            self.engine.sim.states.items()
        ):

            agent = self.engine.sim.agents[
                drone_id
            ]

            drones.append({
                "drone_id": drone_id,
                "role": agent.role,
                "north": state.north,
                "east": state.east,
                "altitude": state.altitude,
                "battery": state.battery,
                "armed": state.armed,
                "failed": state.failed,
                "available": (
                    agent.connected
                    and not state.failed
                    and not state.landing
                ),
                "telemetry_fresh": agent.connected,
                "stabilizing": (
                    agent.task
                    == "RECOVERY_STABILIZATION"
                )
            })

        return drones

    def health_signature(self, drones):

        return tuple(
            (
                drone["drone_id"],
                drone["role"],
                drone["failed"],
                drone["available"],
                drone["armed"],
                drone["stabilizing"],
                self.allocator.eligibility_reason(
                    drone
                )
            )
            for drone in drones
        )

    def map_signature(self, drones):

        return tuple(
            (
                drone["drone_id"],
                len(
                    self.engine.maps[
                        drone["drone_id"]
                    ].observations
                )
            )
            for drone in drones
            if self.allocator.eligibility_reason(
                drone
            ) is None
        )

    def tick(self):

        now = self.engine.sim.simulation_time

        if (
            self.last_tick_time is not None
            and now < self.last_tick_time
        ):
            raise ValueError(
                "Simulation clock moved backwards"
            )

        self.last_tick_time = now

        self.stats["ticks"] += 1

        if self.engine.phase not in self.ACTIVE_PHASES:

            self.stats["inactive_ticks"] += 1

            self.current_plan = None
            self.last_plan_time = None
            self.last_health_signature = None
            self.last_map_signature = None

            return {
                "status": "EXPLORATION_INACTIVE",
                "phase": self.engine.phase,
                "assignments": []
            }

        self.engine.require_safe()

        drones = self.get_drones()

        health = self.health_signature(
            drones
        )

        maps = self.map_signature(
            drones
        )

        if self.last_plan_time is None:

            reason = "INITIAL_PLAN"

        elif health != self.last_health_signature:

            reason = "HEALTH_OR_ROLE_CHANGED"

        elif maps != self.last_map_signature:

            elapsed = now - self.last_plan_time

            if elapsed + 1e-9 < self.replan_interval:

                self.stats["interval_skips"] += 1

                return {
                    "status": "REPLAN_DEFERRED",
                    "simulation_time_s": now,
                    "plan": deepcopy(
                        self.current_plan
                    )
                }

            reason = "MAP_EVIDENCE_CHANGED"

        else:

            self.stats["unchanged_skips"] += 1

            return {
                "status": "PLAN_UNCHANGED",
                "simulation_time_s": now,
                "plan": deepcopy(
                    self.current_plan
                )
            }

        plans = {}

        for drone in drones:

            if self.allocator.eligibility_reason(
                drone
            ) is not None:
                continue

            drone_id = drone["drone_id"]

            plans[drone_id] = self.generator.plan(
                self.engine.maps[drone_id],
                drone
            )

        allocation = self.allocator.allocate(
            drones,
            plans
        )

        self.stats["planning_cycles"] += 1

        counter = {
            "INITIAL_PLAN": "initial_plans",
            "HEALTH_OR_ROLE_CHANGED": "health_replans",
            "MAP_EVIDENCE_CHANGED": "map_replans"
        }[reason]

        self.stats[counter] += 1

        self.current_plan = {
            "plan_id": self.stats[
                "planning_cycles"
            ],
            "simulation_time_s": now,
            "reason": reason,
            "allocation": allocation,
            "local_plans": plans
        }

        self.last_plan_time = now
        self.last_health_signature = health
        self.last_map_signature = maps

        self.events.append({
            "event": "EXPLORATION_REPLANNED",
            "plan_id": self.current_plan["plan_id"],
            "simulation_time_s": now,
            "reason": reason,
            "assignments": len(
                allocation["assignments"]
            ),
            "eligible_drones":
                allocation["eligible_drones"]
        })

        return {
            "status": "PLAN_UPDATED",
            "plan": deepcopy(
                self.current_plan
            )
        }

    def metrics(self):

        return {
            **self.stats,
            "replan_interval_s":
                self.replan_interval,
            "last_plan_time_s":
                self.last_plan_time,
            "target_generator":
                self.generator.metrics(),
            "allocator":
                self.allocator.metrics(),
            "events": deepcopy(self.events)
        }
