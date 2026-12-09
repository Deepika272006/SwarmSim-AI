"""Explicit continuation preparation for lightweight missions."""

from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
)
from backend.app.storage.swarm_state_serializer import restore
from backend.app.storage.mission_checkpoint_manager import (
    MissionCheckpointManager
)


def prepare_resume(
    mission_id, database, approve=None,
    approve_recovery=None, approve_relay=None
):

    store = SwarmCheckpointStore(database)
    saved = store.load(mission_id)

    if saved is None:
        raise ValueError("Checkpoint not found")

    state = saved["state"]

    if state["phase"] != "EXPLORATION":
        raise RuntimeError("Mission phase cannot be resumed")

    if state["safety"]["latched"]:
        raise RuntimeError("Safety latch is active")

    # Recovery continuation requires additional route validation.
    if state["checkpoint_boundary"] not in (
        "MISSION_INITIALIZED",
        "CYCLE_COMPLETED",
        "RECOVERY_COMPLETED"
    ):
        raise RuntimeError("Unsupported continuation boundary")

    mission, progress = restore(state)

    if progress.termination_reason is not None:
        raise RuntimeError("Mission already terminated")

    if progress.next_cycle_id > mission.max_cycles:
        raise RuntimeError("Mission cycle limit reached")

    if progress.idle_cycles >= mission.max_idle_cycles:
        raise RuntimeError("Mission idle limit reached")

    if mission.executor.runtime_monitor.latched:
        raise RuntimeError("Restored safety latch is active")

    from backend.app.storage.recovery_resume_validator import (
        validate_recovery_resume
    )
    from backend.app.storage import recovery_task_state

    if (
        state["checkpoint_boundary"] == "RECOVERY_COMPLETED"
        and "pending_recovery_tasks" not in state
    ):
        raise RuntimeError("Recovery task state missing")

    safety_review = validate_recovery_resume(mission)

    if (
        state["checkpoint_boundary"] == "RECOVERY_COMPLETED"
        and not safety_review["recovery_verified"]
    ):
        raise RuntimeError("Recovery verification missing")

    pending = recovery_task_state.validate(
        getattr(mission, "pending_recovery_tasks", [])
    )

    for callback in (approve_recovery, approve_relay):
        if callback is not None and not callable(callback):
            raise TypeError("Approval callback must be callable")

    review = {
        "mission_id": mission_id,
        "revision": saved["revision"],
        "completed_cycles": progress.completed_cycles,
        "completed_tasks": progress.completed_tasks,
        "next_cycle_id": progress.next_cycle_id,
        "previous_plan_id": progress.previous_plan_id,
        "simulation_time": mission.engine.sim.simulation_time,
        "stationary": True,
        "safety_latched": False
    }

    from copy import deepcopy

    review.update(safety_review)

    review["checkpoint_boundary"] = state["checkpoint_boundary"]
    review["pending_recovery_tasks"] = deepcopy(pending)

    if approve is None or approve(deepcopy(review)) is not True:
        raise PermissionError("Continuation approval required")

    # Reopen the existing manager without creating a new mission.
    manager = MissionCheckpointManager.__new__(
        MissionCheckpointManager
    )

    manager.mission_id = mission_id
    manager.store = store
    manager.revision = saved["revision"]
    manager.history = []

    mission.checkpoint_manager = manager

    mission.recovery.approve = approve_recovery
    mission.healer.approve = approve_relay

    mission._resume_approved = True
    mission._approved_resume_review = deepcopy(review)

    return mission, progress, review
