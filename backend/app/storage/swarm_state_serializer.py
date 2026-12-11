"""Integrated stationary checkpoint for lightweight swarm simulation."""

import json
import math

from backend.app.storage import swarm_drone_state as drone
from backend.app.storage import swarm_map_state as mapping
from backend.app.storage import swarm_network_state as network
from backend.app.storage import swarm_role_state as roles
from backend.app.storage import swarm_safety_state as safety

from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.exploration.autonomous_exploration_mission import (
    AutonomousExplorationMission
)


from backend.app.storage import recovery_task_state
from backend.app.storage import executor_statistics_state


def capture(mission, progress):
    e = mission.engine
    x = mission.executor

    if not e.continuous_mode or not e.autonomous_exploration:
        raise ValueError("Autonomous continuous mode required")

    if x.running or not mission.stationary():
        raise ValueError("Checkpoint requires stationary swarm")

    if e.phase not in ("IDLE", "EXPLORATION", "ABORTED", "COMPLETED"):
        raise ValueError("Unsupported checkpoint phase")

    if x.isolated != x.runtime_monitor.isolated:
        raise ValueError("Isolation mismatch")

    c = e.exploration_controller

    state = {
        "version": 1,
        "configuration": {
            "mission_altitude": e.mission_altitude,
            "minimum_separation": e.minimum_separation,
            "replan_interval": c.replan_interval,
            "max_cycles": mission.max_cycles,
            "max_idle_cycles": mission.max_idle_cycles,
            "max_recoveries": mission.recovery.max_recoveries
        },
        "phase": e.phase,
        "events": e.events,
        "minimum_observed_separation":
            e.minimum_observed_separation,
        "started": mission.started,
        "drone": drone.capture(e.sim, e.environment),
        "environment_profile": getattr(e.environment, "profile", "legacy"),
        "environment_obstacles": e.environment.obstacles,
        "environment_source": getattr(
            e.environment, "source", "synthetic"
        ),
        "environment_geographical_available": getattr(
            e.environment, "geographical_available", False
        ),
        "mapping": mapping.capture(e),
        "network": network.capture(e),
        "roles": roles.capture(e),
        "safety": safety.capture(x.runtime_monitor),
        "progress": progress.capture(),
        "pending_recovery_tasks":
            recovery_task_state.validate(
                recovery_task_state.capture(x)
                + getattr(mission, "pending_recovery_tasks", [])
            ),
        "executor_statistics":
            executor_statistics_state.capture(x),
        "recovery_history": mission.recovery.history,
        "healing_history": mission.healer.history,
        "exploration": {
            "stats": c.stats,
            "events": c.events,
            "last_plan_time": c.last_plan_time,
            "last_tick_time": c.last_tick_time
        }
    }

    return json.loads(json.dumps(state, allow_nan=False))


def restore(payload):
    """Construct a fresh engine; never automatically resume motion."""

    p = json.loads(json.dumps(payload, allow_nan=False))

    if p["version"] != 1:
        raise ValueError("Unsupported swarm state version")

    cfg = p["configuration"]

    if p["phase"] not in (
        "IDLE", "EXPLORATION", "ABORTED", "COMPLETED"
    ):
        raise ValueError("Unsupported checkpoint phase")

    from backend.app.mapping.virtual_environment import VirtualEnvironment
    profile = p.get("environment_profile", "legacy")
    environment = (VirtualEnvironment() if profile == "legacy" else
                   VirtualEnvironment.from_deployment(*p["drone"]["origin"], profile))
    import math

    source = p.get("environment_source", "synthetic")

    saved_obstacles = p.get(
        "environment_obstacles",
        environment.obstacles
    )

    if source not in ("synthetic", "OpenStreetMap"):
        raise ValueError("Invalid environment source")

    if not isinstance(saved_obstacles, list):
        raise ValueError("Invalid checkpoint obstacles")

    for obstacle in saved_obstacles:

        try:

            bounds = [
                obstacle["north_min"],
                obstacle["north_max"],
                obstacle["east_min"],
                obstacle["east_max"]
            ]

            valid = (
                all(math.isfinite(v) for v in bounds)
                and bounds[0] <= bounds[1]
                and bounds[2] <= bounds[3]
                and isinstance(obstacle["name"], str)
            )

        except (KeyError, TypeError, ValueError):

            valid = False

        if not valid:
            raise ValueError("Invalid checkpoint geometry")

    if source == "OpenStreetMap":

        environment.obstacles = saved_obstacles

    elif saved_obstacles != environment.obstacles:

        raise ValueError("Checkpoint environment mismatch")

    environment.source = source

    environment.geographical_available = (
        source == "OpenStreetMap"
    )
    sim = drone.restore(
        p["drone"], cfg["minimum_separation"], environment=environment
    )

    e = UnifiedMissionEngine(
        sim.converter,
        sim.reference_altitude,
        mission_altitude=cfg["mission_altitude"],
        minimum_separation=cfg["minimum_separation"],
        continuous_mode=True,
        autonomous_exploration=True,
        exploration_replan_interval=cfg["replan_interval"],
        environment=environment
    )

    # Preserve the simulator references used by the engine.
    e.sim.states = sim.states
    e.sim.simulation_time = sim.simulation_time
    e.sim.publish_telemetry()

    e.mesh.update(e.sim.states)

    mapping.restore(e, p["mapping"])
    network.restore(e, p["network"])
    roles.restore(e, p["roles"])

    progress = MissionProgress.restore(p["progress"])

    if progress.started_at > e.sim.simulation_time:
        raise ValueError("Invalid mission start time")

    if len(progress.cycles) > cfg["max_cycles"]:
        raise ValueError("Cycle limit exceeded")

    mission = AutonomousExplorationMission(
        e,
        max_cycles=cfg["max_cycles"],
        max_idle_cycles=cfg["max_idle_cycles"],
        max_recoveries=cfg["max_recoveries"]
    )

    safety.restore(
        mission.executor.runtime_monitor,
        p["safety"]
    )

    mission.executor.isolated = (
        mission.executor.runtime_monitor.isolated
    )

    if type(p["started"]) is not bool:
        raise ValueError("Invalid mission started flag")

    mission.started = p["started"]
    mission.cycles = progress.cycles

    mission.pending_recovery_tasks = (
        recovery_task_state.validate(
            p.get("pending_recovery_tasks", [])
        )
    )

    if "executor_statistics" in p:
        executor_statistics_state.restore(
            mission.executor,
            p["executor_statistics"]
        )

    mission.recovery.history = p["recovery_history"]
    mission.healer.history = p["healing_history"]

    c = e.exploration_controller
    saved = p["exploration"]

    if set(saved["stats"]) != set(c.stats):
        raise ValueError("Exploration statistics mismatch")

    if any(
        type(v) is not int or v < 0
        for v in saved["stats"].values()
    ):
        raise ValueError("Invalid exploration counters")

    if saved["stats"]["planning_cycles"] < progress.previous_plan_id:
        raise ValueError("Exploration plan sequence rollback")

    c.stats = saved["stats"]
    c.events = saved["events"]

    for key in ("last_plan_time", "last_tick_time"):
        t = saved[key]

        if t is not None and (
            type(t) not in (int, float)
            or not math.isfinite(t)
            or not 0 <= t <= e.sim.simulation_time
        ):
            raise ValueError("Invalid exploration timestamp")

        setattr(c, key, t)

    # Never replay a previously generated movement plan.
    c.current_plan = None
    c.last_health_signature = None
    c.last_map_signature = None

    e.phase = p["phase"]
    e.events = p["events"]

    minimum = p["minimum_observed_separation"]

    if (
        type(minimum) not in (int, float)
        or not math.isfinite(minimum)
        or minimum < e.minimum_separation
        or minimum > e.sim.minimum_separation() + 1e-6
    ):
        raise ValueError("Invalid historical separation")

    e.minimum_observed_separation = minimum

    e.require_safe()

    if not mission.stationary():
        raise ValueError("Restored swarm is not stationary")

    # Explicitly prevent use of the normal takeoff/run path.
    mission.started = True

    return mission, progress
