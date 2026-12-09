"""Automatic stationary mission checkpoints."""

from backend.app.storage.swarm_checkpoint_store import (
    SwarmCheckpointStore
)
from backend.app.storage.swarm_state_serializer import capture


class MissionCheckpointManager:

    def __init__(self, mission_id, database):
        if not isinstance(mission_id, str) or not mission_id.strip():
            raise ValueError("Invalid mission ID")

        self.mission_id = mission_id
        self.store = SwarmCheckpointStore(database)
        self.revision = 0
        self.history = []

        if self.store.load(mission_id) is not None:
            raise ValueError(
                "Mission checkpoint already exists"
            )

    def save(self, mission, progress, boundary):
        if mission.executor.running:
            raise RuntimeError("Executor is still running")

        if not mission.stationary():
            raise RuntimeError("Swarm is not stationary")

        mission.engine.require_safe()

        state = capture(mission, progress)
        state["checkpoint_boundary"] = boundary

        revision = self.store.save(
            self.mission_id,
            state,
            expected_revision=self.revision
        )

        self.revision = revision

        self.history.append({
            "revision": revision,
            "boundary": boundary,
            "cycle": len(progress.cycles),
            "simulation_time":
                mission.engine.sim.simulation_time
        })

        print(
            f"CHECKPOINT {revision} | "
            f"{boundary} | "
            f"CYCLE {len(progress.cycles)}",
            flush=True
        )

        return revision

    def latest(self):
        return self.store.load(self.mission_id)
