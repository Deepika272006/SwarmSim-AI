"""High-level orchestration for lightweight swarm missions."""

from copy import deepcopy
from pathlib import Path

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)
from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)
from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)
from backend.app.storage.mission_checkpoint_manager import (
    MissionCheckpointManager
)


class UnifiedMissionOrchestrator:

    def __init__(
        self,
        configuration,
        database="data/orchestrated_missions.db",
        approve_recovery=None,
        approve_relay=None,
        deployment=None,
        environment_profile="urban"
    ):

        if not isinstance(
            configuration, MissionConfiguration
        ):
            raise TypeError("Validated configuration required")

        for callback in (approve_recovery, approve_relay):
            if callback is not None and not callable(callback):
                raise TypeError("Invalid approval callback")

        self.configuration = configuration
        self.database = database
        self.status = "READY"
        self.report = None
        self.error = None
        self.approval_history = []

        c = configuration

        from backend.app.mapping.virtual_environment import VirtualEnvironment
        origin = (47.3979709, 8.5461636)
        reference_altitude = 488.218
        environment = None
        if deployment is not None:
            origin = (deployment["origin"]["latitude"], deployment["origin"]["longitude"])
            reference_altitude = 0.0  # synthetic local datum, not measured elevation
            environment = VirtualEnvironment.from_geographical_deployment(*origin, environment_profile)

        self.engine = UnifiedMissionEngine(
            CoordinateConverter(
                *origin
            ),
            reference_altitude,
            mission_altitude=c.mission_altitude,
            minimum_separation=c.minimum_separation,
            continuous_mode=True,
            autonomous_exploration=True,
            exploration_replan_interval=c.replan_interval,
            environment=environment
        )

        if getattr(
            self.engine.environment,
            "geographical_available",
            False
        ):
            self.engine.require_safe()

        self.mission = AutonomousExplorationMission(
            self.engine,
            max_cycles=c.max_cycles,
            max_idle_cycles=c.max_idle_cycles,
            max_recoveries=c.max_recoveries,
            approve_recovery=self.approval_wrapper(
                "RECOVERY", approve_recovery
            ) if c.enable_recovery else None,
            approve_relay=self.approval_wrapper(
                "NETWORK_HEALING", approve_relay
            ) if c.enable_network_healing else None
        )

        self.checkpoint_manager = None

        if c.enable_checkpoints:

            Path(database).parent.mkdir(
                parents=True, exist_ok=True
            )

            self.checkpoint_manager = (
                MissionCheckpointManager(
                    c.mission_id, database
                )
            )

            self.mission.checkpoint_manager = (
                self.checkpoint_manager
            )

    def approval_wrapper(self, category, callback):

        if callback is None:
            return None

        def review(request):

            approved = (
                callback(deepcopy(request)) is True
            )

            self.approval_history.append({
                "category": category,
                "simulation_time":
                    self.engine.sim.simulation_time,
                "request": deepcopy(request),
                "approved": approved
            })

            return approved

        return review

    def snapshot(self):

        import math

        evidence = {}

        for local_map in self.engine.maps.values():

            for cell, values in local_map.cell_evidence.copy().items():

                evidence.setdefault(cell, {}).update(
                    values.copy()
                )

        cells = []

        for (row, col), values in evidence.items():

            log_odds = math.fsum(values.values())

            log_odds = max(-20.0, min(20.0, log_odds))

            probability = 1 / (1 + math.exp(-log_odds))

            north = float(row) - 49.5
            east = float(col) - 49.5

            if -20 <= north <= 100 and 0 <= east <= 150:

                occupancy = (
                    1 if probability >= 0.7
                    else 0 if probability <= 0.3
                    else 2
                )

                cells.append([
                    north, east, occupancy
                ])

        observed_count = len(evidence)
        total_cells = 200 * 200

        roles = {
            d["drone_id"]: d["role"]
            for d in self.engine.exploration_controller.get_drones()
        }

        return {
            "environment": {
                "obstacles": self.engine.environment.obstacles,
                "profile": getattr(self.engine.environment, "profile", "legacy"),
                "source": getattr(
                    self.engine.environment,
                    "source",
                    "synthetic"
                ),
                "geographical_available": getattr(
                    self.engine.environment,
                    "geographical_available",
                    False
                ),
                "observed_cells": cells,
                "observed_cell_count": observed_count,
                "coverage_percent": round(
                    100 * observed_count / total_cells, 2
                )
            },
            "recovery_history": self.mission.recovery.history,
            "network_healing": self.mission.healer.history,
            "mission_id":
                self.configuration.mission_id,
            "status": self.status,
            "phase": self.engine.phase,
            "simulation_time":
                self.engine.sim.simulation_time,
            "completed_cycle_records":
                len(self.mission.cycles),
            "configuration":
                self.configuration.to_dict(),
            "checkpoint_revision": (
                self.checkpoint_manager.revision
                if self.checkpoint_manager else None
            ),
            "safety_latched":
                self.mission.executor.runtime_monitor.latched,
            "isolated_drones":
                sorted(self.mission.executor.isolated),
            "error": self.error,
            "drones": [
                {
                    "drone_id": d,
                    "role": roles.get(d, "UNKNOWN"),
                    "north": s.north,
                    "east": s.east,
                    "altitude": s.altitude,
                    "battery": s.battery,
                    "armed": s.armed,
                    "failed": s.failed
                }
                for d, s in sorted(
                    self.engine.sim.states.items()
                )
            ]
        }

    def run(self):

        if self.status != "READY":
            raise RuntimeError(
                "Orchestrator cannot be reused"
            )

        self.status = "RUNNING"

        try:

            result = self.mission.run()

            self.status = result["mission_status"]

            self.report = {
                **result,
                "mission_id":
                    self.configuration.mission_id,
                "configuration":
                    self.configuration.to_dict(),
                "approval_history":
                    deepcopy(self.approval_history),
                "checkpoint_revision": (
                    self.checkpoint_manager.revision
                    if self.checkpoint_manager else None
                )
            }

            return deepcopy(self.report)

        except Exception as error:

            self.status = "FAILED"
            self.error = str(error)

            raise
