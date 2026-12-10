"""Validated configuration for autonomous swarm missions."""

from dataclasses import dataclass, asdict
import math
import re


@dataclass(frozen=True)
class MissionConfiguration:

    mission_id: str

    drone_count: int = 10
    mission_altitude: float = 10.0
    minimum_separation: float = 5.0
    max_cycles: int = 3
    max_idle_cycles: int = 3
    max_recoveries: int = 2
    replan_interval: float = 5.0

    enable_recovery: bool = True
    enable_network_healing: bool = True
    enable_checkpoints: bool = True

    def __post_init__(self):

        if not isinstance(self.mission_id, str):
            raise ValueError("Invalid mission ID")

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{1,64}", self.mission_id
        ):
            raise ValueError("Invalid mission ID format")

        if type(self.drone_count) is not int:
            raise ValueError("Invalid drone count")

        if self.drone_count != 10:
            raise ValueError(
                f"Invalid fleet size: You requested {self.drone_count} drones. "
                "Current intelligence mode requires exactly 10 drones."
            )

        limits = {
            "mission_altitude": (5.0, 50.0),
            "minimum_separation": (5.0, 9.0),
            "replan_interval": (1.0, 60.0)
        }

        for name, bounds in limits.items():

            value = getattr(self, name)

            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not bounds[0] <= value <= bounds[1]
            ):
                raise ValueError(
                    f"Invalid configuration: {name}"
                )

        integer_limits = {
            "max_cycles": (1, 100),
            "max_idle_cycles": (1, 100),
            "max_recoveries": (1, 10)
        }

        for name, bounds in integer_limits.items():

            value = getattr(self, name)

            if (
                type(value) is not int
                or not bounds[0] <= value <= bounds[1]
            ):
                raise ValueError(
                    f"Invalid configuration: {name}"
                )

        for name in (
            "enable_recovery",
            "enable_network_healing",
            "enable_checkpoints"
        ):

            if type(getattr(self, name)) is not bool:
                raise ValueError(
                    f"Invalid feature flag: {name}"
                )

    def to_dict(self):
        return asdict(self)
