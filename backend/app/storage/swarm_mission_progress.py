"""Persistent exploration progress at stationary cycle boundaries."""

import math
from copy import deepcopy
from dataclasses import dataclass, field, asdict


@dataclass
class MissionProgress:
    started_at: float = 0.0
    initial_coverage: dict = field(default_factory=dict)
    cycles: list = field(default_factory=list)
    idle_cycles: int = 0
    termination_reason: str | None = None

    @property
    def previous_plan_id(self):
        return self.cycles[-1]["plan_id"] if self.cycles else 0

    @property
    def next_cycle_id(self):
        return len(self.cycles) + 1

    @property
    def completed_cycles(self):
        return sum(
            c["status"] == "EXECUTION_COMPLETED"
            for c in self.cycles
        )

    @property
    def completed_tasks(self):
        return sum(
            len(c["completed_drones"])
            for c in self.cycles
        )

    @property
    def total_distance(self):
        return sum(c["distance_m"] for c in self.cycles)

    @property
    def participating_drones(self):
        return sorted({
            d for c in self.cycles
            for d in c["completed_drones"]
        })

    @property
    def deferred_drones(self):
        return sorted({
            int(d) for c in self.cycles
            for d in c["deferred_routes"]
        })

    def append_cycle(self, cycle):
        c = deepcopy(cycle)

        if self.termination_reason is not None:
            raise ValueError("Mission already terminated")

        if (
            type(c["cycle_id"]) is not int
            or c["cycle_id"] != self.next_cycle_id
        ):
            raise ValueError("Invalid cycle sequence")

        if (
            type(c["plan_id"]) is not int
            or c["plan_id"] <= self.previous_plan_id
        ):
            raise ValueError("Old or duplicate plan")

        distance = c["distance_m"]

        if (
            type(distance) not in (int, float)
            or not math.isfinite(distance)
            or distance < 0
        ):
            raise ValueError("Invalid distance")

        drones = c["completed_drones"]

        if (
            not isinstance(drones, list)
            or any(type(d) is not int or not 1 <= d <= 10
                   for d in drones)
            or len(set(drones)) != len(drones)
        ):
            raise ValueError("Invalid completed drones")

        if not isinstance(c["deferred_routes"], dict):
            raise ValueError("Invalid deferred routes")

        deferred = {}

        for key, value in c["deferred_routes"].items():
            d = int(key)

            if not 1 <= d <= 10 or d in deferred:
                raise ValueError("Invalid deferred drone")

            deferred[d] = value

        c["deferred_routes"] = deferred

        if not isinstance(c["status"], str) or not c["status"]:
            raise ValueError("Invalid cycle status")

        self.cycles.append(c)

        if c["status"] == "EXECUTION_COMPLETED":
            self.idle_cycles = 0
        elif c["status"] != "EXECUTION_INTERRUPTED":
            self.idle_cycles += 1

    def capture(self):
        return {"version": 1, **asdict(self)}

    @classmethod
    def restore(cls, payload):
        p = deepcopy(payload)

        if p["version"] != 1:
            raise ValueError("Unsupported progress version")

        started = p["started_at"]

        if (
            type(started) not in (int, float)
            or not math.isfinite(started)
            or started < 0
        ):
            raise ValueError("Invalid start time")

        if not isinstance(p["initial_coverage"], dict):
            raise ValueError("Invalid initial coverage")

        obj = cls(
            started_at=started,
            initial_coverage=p["initial_coverage"]
        )

        for cycle in p["cycles"]:
            obj.append_cycle(cycle)

        if obj.idle_cycles != p["idle_cycles"]:
            raise ValueError("Idle counter mismatch")

        reason = p["termination_reason"]

        if reason is not None and not isinstance(reason, str):
            raise ValueError("Invalid termination reason")

        obj.termination_reason = reason

        return obj
