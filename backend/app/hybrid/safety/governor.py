import math
import time
import secrets

from dataclasses import dataclass, replace

from backend.app.hybrid.core.contracts import (
    Cmd, Denial, Phase, LEGAL, finite_vector
)

from backend.app.hybrid.core.prediction import (
    min_predicted_gap
)


from backend.app.hybrid.core.trajectory import (
    shared_gap, simulator_targets
)


@dataclass(frozen=True)
class Authorization:

    cmd: Cmd
    expires: float
    revision: int
    token: str



def target_aware_gap(me, other, target, speed, t, horizon=6.0):

    delta = tuple(
        b-a for a,b in zip(me.pos, target)
    )

    distance = math.hypot(*delta)

    travel_time = distance/speed

    velocity = (
        tuple(speed*d/distance for d in delta)
        if distance > 1e-9
        else (0.0, 0.0, 0.0)
    )

    radius = (
        1.0
        + 5.0*me.age("position", t)
        + 5.0*other.age("position", t)
    )

    def position_at(seconds):

        elapsed = min(seconds, travel_time)

        return tuple(
            p+v*elapsed
            for p,v in zip(me.pos, velocity)
        )

    def interval_gap(start, end, moving):

        own = position_at(start)

        peer = tuple(
            p+v*start
            for p,v in zip(other.pos, other.vel)
        )

        relative = tuple(
            a-b for a,b in zip(own, peer)
        )

        own_velocity = (
            velocity if moving
            else (0.0, 0.0, 0.0)
        )

        relative_velocity = tuple(
            a-b for a,b in zip(
                own_velocity, other.vel
            )
        )

        vv = sum(
            v*v for v in relative_velocity
        )

        closest = (
            max(0.0, min(
                end-start,
                -sum(
                    r*v for r,v in zip(
                        relative, relative_velocity
                    )
                )/vv
            ))
            if vv > 1e-12 else 0.0
        )

        return math.hypot(*(
            r+v*closest
            for r,v in zip(
                relative, relative_velocity
            )
        )) - radius

    split = min(travel_time, horizon)

    gaps = [
        interval_gap(0.0, split, True)
    ]

    if split < horizon:
        gaps.append(
            interval_gap(split, horizon, False)
        )

    return min(gaps)


class SafetyGovernor:

    def __init__(self, registry):

        self.registry = registry
        self.timeout = 2.0
        self.minimum_separation = 5.0
        self.minimum_rtf = 0.9
        self.issued = {}
        self.aborted = False
        self.simulator = None

    def inside_fence(self, pos):

        east, north, altitude = pos

        return (
            0 <= east <= 150
            and -20 <= north <= 100
            and -0.5 <= altitude <= 50
        )

    def authorize(self, cmd, rtf=None, t=None):

        t = time.monotonic() if t is None else t

        revision, states = self.registry.snapshot()

        reasons = []

        if cmd.kind not in (
            "TAKEOFF", "GOTO", "HOLD", "LAND"
        ):
            return Denial(cmd, ("Unknown command",))

        if cmd.drone_id not in states:
            return Denial(cmd, ("Unknown drone",))

        me = states[cmd.drone_id]

        if self.aborted:
            reasons.append("Safety latch active")

        if not self.registry.complete():
            reasons.append("Incomplete swarm membership")

        for state in states.values():

            if not state.fresh(t, self.timeout):
                reasons.append(
                    f"{state.id}: stale telemetry"
                )

            if not finite_vector(state.pos):
                reasons.append(
                    f"{state.id}: invalid position"
                )

            elif not self.inside_fence(state.pos):
                reasons.append(
                    f"{state.id}: outside geofence"
                )

        if me.backend == "px4":

            if (
                rtf is None
                or not math.isfinite(rtf)
                or rtf < self.minimum_rtf
            ):
                reasons.append("RTF gate rejected")

        phases = {
            "TAKEOFF": Phase.TAKEOFF,
            "GOTO": Phase.NAVIGATION,
            "HOLD": Phase.HOLD,
            "LAND": Phase.LANDING
        }

        wanted = phases[cmd.kind]

        if wanted not in LEGAL.get(me.phase, set()):
            reasons.append("Illegal phase transition")

        if (
            not math.isfinite(cmd.speed)
            or not 0 < cmd.speed <= 5
        ):
            reasons.append("Invalid command speed")

        if cmd.kind in ("TAKEOFF", "GOTO", "LAND"):

            if cmd.target is None:
                reasons.append("Missing target")

            elif not finite_vector(cmd.target):
                reasons.append("Invalid target")

            elif not self.inside_fence(cmd.target):
                reasons.append("Target outside geofence")

        if cmd.kind == "TAKEOFF":

            if me.in_air:
                reasons.append("Already airborne")

            if cmd.target is not None and finite_vector(cmd.target):
                if cmd.target[2] <= me.pos[2]:
                    reasons.append("Invalid takeoff altitude")

        if cmd.kind == "GOTO":

            if not me.armed or not me.in_air:
                reasons.append("Drone not airborne")

        if reasons:
            return Denial(cmd, tuple(reasons))

        target = (
            me.pos if cmd.kind == "HOLD"
            else cmd.target
        )

        delta = tuple(
            b-a for a,b in zip(me.pos, target)
        )

        distance = math.hypot(*delta)

        velocity = (
            tuple(cmd.speed*d/distance for d in delta)
            if distance > 1e-9
            else (0.0, 0.0, 0.0)
        )

        hypothetical = replace(
            me, vel=velocity
        )

        for other in states.values():

            if other.id == me.id:
                continue

            if self.simulator is None:

                gap = target_aware_gap(
                    me, other, target,
                    cmd.speed, t
                )

            else:

                gap = shared_gap(
                    me, other, t,
                    simulator_targets(
                        self.simulator
                    ),
                    self.simulator.horizontal_speed,
                    self.simulator.vertical_speed,
                    command=cmd
                )

            if gap < self.minimum_separation:

                reasons.append(
                    f"Predicted collision risk: "
                    f"{me.id}/{other.id}: {gap:.3f}m"
                )

        if reasons:
            return Denial(cmd, tuple(reasons))

        auth = Authorization(
            cmd=cmd,
            expires=t+0.5,
            revision=revision,
            token=secrets.token_hex(16)
        )

        self.issued = {
            key: value
            for key,value in self.issued.items()
            if value.expires > t
        }

        self.issued[auth.token] = auth

        return auth

    def consume(self, auth, t=None):

        t = time.monotonic() if t is None else t

        if not isinstance(auth, Authorization):
            return False

        original = self.issued.pop(
            auth.token, None
        )

        revision, _ = self.registry.snapshot()

        return (
            not self.aborted
            and original is auth
            and t < auth.expires
            and revision == auth.revision
        )

    def abort(self):

        self.aborted = True
        self.issued.clear()
