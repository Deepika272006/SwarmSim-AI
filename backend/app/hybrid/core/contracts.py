from __future__ import annotations

import math
import time

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Mapping


now = time.monotonic

REQUIRED = (
    "position",
    "velocity",
    "armed",
    "in_air"
)


class Phase(str, Enum):

    GROUNDED = "GROUNDED"
    PREFLIGHT = "PREFLIGHT"
    TAKEOFF = "TAKEOFF"
    NAVIGATION = "NAVIGATION"
    HOLD = "HOLD"
    LANDING = "LANDING"
    LANDED = "LANDED"
    FAILED = "FAILED"


LEGAL = {
    Phase.GROUNDED: {Phase.PREFLIGHT},
    Phase.PREFLIGHT: {
        Phase.TAKEOFF,
        Phase.GROUNDED
    },
    Phase.TAKEOFF: {
        Phase.NAVIGATION,
        Phase.HOLD,
        Phase.LANDING
    },
    Phase.NAVIGATION: {
        Phase.NAVIGATION,
        Phase.HOLD,
        Phase.LANDING
    },
    Phase.HOLD: {
        Phase.NAVIGATION,
        Phase.LANDING
    },
    Phase.LANDING: {Phase.LANDED},
    Phase.LANDED: {Phase.GROUNDED},
    Phase.FAILED: {Phase.LANDING}
}


def finite_vector(values):

    return (
        len(values) == 3
        and all(math.isfinite(v) for v in values)
    )


def px4_local_to_world(ned, spawn_enu):

    n, e, d = ned

    return (
        spawn_enu[0] + e,
        spawn_enu[1] + n,
        spawn_enu[2] - d
    )


def global_to_world(
    converter,
    latitude,
    longitude,
    absolute_altitude,
    reference_altitude
):

    north, east = converter.global_to_local(
        latitude, longitude
    )

    return (
        east,
        north,
        absolute_altitude - reference_altitude
    )


@dataclass(frozen=True)
class DroneState:

    id: str
    backend: str
    pos: tuple
    vel: tuple
    battery: float
    armed: bool
    in_air: bool
    phase: Phase

    rx: Mapping = field(default_factory=dict)

    connected: bool = True

    def __post_init__(self):

        if self.backend not in ("px4", "lite"):
            raise ValueError("Unknown backend")

        object.__setattr__(
            self, "pos", tuple(self.pos)
        )

        object.__setattr__(
            self, "vel", tuple(self.vel)
        )

        object.__setattr__(
            self,
            "rx",
            MappingProxyType(dict(self.rx))
        )

    def age(self, stream, t):

        stamp = self.rx.get(stream, 0.0)

        if not math.isfinite(stamp) or stamp <= 0:
            return math.inf

        age = t - stamp

        if not math.isfinite(age) or age < 0:
            return math.inf

        return age

    def fresh(self, t, timeout=2.0):

        return (
            self.connected
            and finite_vector(self.pos)
            and finite_vector(self.vel)
            and all(
                self.age(s, t) <= timeout
                for s in REQUIRED
            )
        )


@dataclass(frozen=True)
class Cmd:

    drone_id: str
    kind: str
    target: tuple | None = None
    speed: float = 2.0

    def __post_init__(self):

        if self.target is not None:
            object.__setattr__(
                self,
                "target",
                tuple(self.target)
            )


@dataclass(frozen=True)
class Denial:

    cmd: Cmd
    reasons: tuple


class DroneAdapter(ABC):

    id: str
    backend: str

    @abstractmethod
    async def connect(self):
        ...

    @abstractmethod
    def snapshot(self) -> DroneState:
        ...

    @abstractmethod
    async def execute(self, auth):
        ...

    @abstractmethod
    async def emergency_land(self) -> bool:
        ...

    @abstractmethod
    async def disconnect(self):
        ...
