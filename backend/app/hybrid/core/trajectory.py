import math

from .prediction import (
    prediction_state,
    closest_approach
)

from .contracts import finite_vector


def simulator_targets(simulator):

    return {
        f"D{i:02d}": (
            s.target_east,
            s.target_north,
            s.target_altitude
        )
        for i, s in simulator.states.items()
        if s.armed and not s.failed
    }


def trajectory(
    state, t, targets,
    horizontal_speed=2.0,
    vertical_speed=1.0,
    horizon=6.0,
    command=None
):

    base = prediction_state(
        state, t, horizon, 5.0
    )

    if base is None:
        return None

    pos, vel, radius = base

    target = targets.get(state.id)

    if command is not None:

        target = (
            pos if command.kind == "HOLD"
            else command.target
        )

        if command.kind == "LAND":
            target = (pos[0], pos[1], 0.0)

        elif command.kind == "TAKEOFF":
            target = (
                pos[0], pos[1], target[2]
            )

    bounded = (
        state.fresh(t)
        and target is not None
        and (
            state.backend == "lite"
            or command is not None
        )
    )

    if not bounded:

        return (
            pos, vel,
            horizon, horizon, radius
        )

    if not finite_vector(target):
        raise ValueError("Invalid trajectory target")

    if not all(
        math.isfinite(v) and 0 < v <= 5
        for v in (
            horizontal_speed,
            vertical_speed
        )
    ):
        raise ValueError("Invalid trajectory speed")

    dx, dy, dz = (
        q-p for p,q in zip(pos, target)
    )

    horizontal_distance = math.hypot(dx, dy)

    if state.backend == "lite":

        hs = horizontal_speed
        vs = vertical_speed

    else:

        hs = command.speed
        vs = command.speed

    vx = (
        hs*dx/horizontal_distance
        if horizontal_distance > 1e-9
        else 0.0
    )

    vy = (
        hs*dy/horizontal_distance
        if horizontal_distance > 1e-9
        else 0.0
    )

    vz = (
        math.copysign(vs, dz)
        if abs(dz) > 1e-9
        else 0.0
    )

    return (
        pos,
        (vx, vy, vz),
        min(horizontal_distance/hs, horizon),
        min(abs(dz)/vs, horizon),
        radius
    )


def position_at(tr, seconds):

    p, v, th, tv, radius = tr

    return (
        p[0]+v[0]*min(seconds, th),
        p[1]+v[1]*min(seconds, th),
        p[2]+v[2]*min(seconds, tv)
    )


def velocity_at(tr, seconds):

    p, v, th, tv, radius = tr

    return (
        v[0] if seconds < th else 0.0,
        v[1] if seconds < th else 0.0,
        v[2] if seconds < tv else 0.0
    )


def shared_gap(
    a, b, t, targets,
    horizontal_speed=2.0,
    vertical_speed=1.0,
    horizon=6.0,
    command=None
):

    if not math.isfinite(horizon) or horizon < 0:
        raise ValueError("Invalid horizon")

    ta = trajectory(
        a, t, targets,
        horizontal_speed,
        vertical_speed,
        horizon,
        command if command and
        command.drone_id == a.id else None
    )

    tb = trajectory(
        b, t, targets,
        horizontal_speed,
        vertical_speed,
        horizon,
        command if command and
        command.drone_id == b.id else None
    )

    if ta is None or tb is None:
        return -math.inf

    boundaries = sorted({
        0.0, horizon,
        ta[2], ta[3],
        tb[2], tb[3]
    })

    minimum = math.dist(ta[0], tb[0])

    for start, end in zip(
        boundaries, boundaries[1:]
    ):

        distance, _ = closest_approach(
            position_at(ta, start),
            velocity_at(ta, start),
            position_at(tb, start),
            velocity_at(tb, start),
            end-start
        )

        minimum = min(minimum, distance)

    return minimum-ta[4]-tb[4]
