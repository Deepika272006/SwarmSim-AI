import json
import os
import time
from pathlib import Path


class DashboardPublisher:

    def __init__(
        self,
        path="frontend/live/telemetry.json",
        interval=0.5
    ):

        self.path = Path(path)
        self.path.parent.mkdir(
            parents=True, exist_ok=True
        )

        self.interval = interval
        self.last_publish = 0.0

    def publish(self, executor, states, force=False):

        now = time.monotonic()

        if not force:
            if now - self.last_publish < self.interval:
                return False

        isolated = set(
            executor.resilience.isolated
        )

        drones = []

        for i, s in sorted(states.items()):

            drones.append({
                "id": i,
                "backend": s.backend,
                "east": s.pos[0],
                "north": s.pos[1],
                "altitude": s.pos[2],
                "battery": s.battery,
                "armed": s.armed,
                "in_air": s.in_air,
                "connected": s.connected,
                "isolated": i in isolated
            })

        data = {
            "timestamp": time.time(),
            "mode": "HYBRID",
            "drones": drones,
            "isolated_drones": sorted(isolated),
            "rtf": executor.rtf_monitor.value(),
            "events": executor.events[-30:],
            "relay_history": (
                executor.relay_execution.history
            ),
            "completed_tasks": len(
                executor.explorer.completed
            )
        }

        temporary = self.path.with_suffix(".tmp")

        temporary.write_text(
            json.dumps(data, allow_nan=False)
        )

        os.replace(temporary, self.path)

        self.last_publish = now

        return True
