import math

from itertools import combinations

from .contracts import finite_vector


def dot(a, b):

    return sum(x*y for x, y in zip(a, b))


def closest_approach(
    pos_a,
    vel_a,
    pos_b,
    vel_b,
    horizon=6.0
):

    if not all(
        finite_vector(v)
        for v in (pos_a, vel_a, pos_b, vel_b)
    ):
        raise ValueError("Invalid prediction state")

    if not math.isfinite(horizon) or horizon < 0:
        raise ValueError("Invalid horizon")

    r = tuple(
        a-b for a, b in zip(pos_a, pos_b)
    )

    v = tuple(
        a-b for a, b in zip(vel_a, vel_b)
    )

    vv = dot(v, v)

    t = (
        max(0.0, min(horizon, -dot(r, v)/vv))
        if vv > 1e-12
        else 0.0
    )

    distance = math.hypot(
        *(a+b*t for a, b in zip(r, v))
    )

    return distance, t


def prediction_state(
    state,
    t,
    horizon,
    vmax
):

    if not finite_vector(state.pos):
        return None

    if state.fresh(t):

        age = state.age("position", t)

        return (
            state.pos,
            state.vel,
            0.5 + vmax*age
        )

    age = state.age("position", t)

    if not math.isfinite(age):
        return None

    return (
        state.pos,
        (0.0, 0.0, 0.0),
        0.5 + vmax*(age+horizon)
    )


def min_predicted_gap(
    a,
    b,
    t,
    horizon=6.0,
    vmax=5.0
):

    pa = prediction_state(
        a, t, horizon, vmax
    )

    pb = prediction_state(
        b, t, horizon, vmax
    )

    if pa is None or pb is None:
        return -math.inf

    distance, _ = closest_approach(
        pa[0], pa[1],
        pb[0], pb[1],
        horizon
    )

    return distance - pa[2] - pb[2]



def bounded_gap(a, b, t, targets, horizon=6.0):

    pa = prediction_state(a, t, horizon, 5.0)
    pb = prediction_state(b, t, horizon, 5.0)

    if pa is None or pb is None:
        return -math.inf

    def trajectory(state, prediction):

        pos, vel, radius = prediction

        target = targets.get(state.id)

        if (
            state.backend != "lite"
            or target is None
            or not state.fresh(t)
        ):
            return pos, vel, horizon, radius

        if not finite_vector(target):
            return pos, vel, horizon, radius

        speed = math.hypot(*vel)

        if speed <= 1e-9:
            return pos, vel, horizon, radius

        delta = tuple(
            q-p for p,q in zip(pos, target)
        )

        distance = math.hypot(*delta)

        if distance <= 1e-9:
            return pos, vel, 0.0, radius

        direction = tuple(
            d/distance for d in delta
        )

        alignment = dot(vel, direction)/speed

        # Unexpected direction: retain the
        # conservative measured-velocity model.
        if alignment < 0.999:
            return pos, vel, horizon, radius

        return (
            pos,
            vel,
            min(distance/speed, horizon),
            radius
        )

    ta = trajectory(a, pa)
    tb = trajectory(b, pb)

    boundaries = sorted({
        0.0, ta[2], tb[2], horizon
    })

    def at(tr, seconds):

        pos, vel, stop, radius = tr

        return tuple(
            p+v*min(seconds, stop)
            for p,v in zip(pos, vel)
        )

    minimum = math.inf

    for start, end in zip(
        boundaries, boundaries[1:]
    ):

        va = (
            ta[1] if start < ta[2]
            else (0.0, 0.0, 0.0)
        )

        vb = (
            tb[1] if start < tb[2]
            else (0.0, 0.0, 0.0)
        )

        distance, _ = closest_approach(
            at(ta, start), va,
            at(tb, start), vb,
            end-start
        )

        minimum = min(minimum, distance)

    return minimum-ta[3]-tb[3]


def evaluate_swarm(
    states,
    t,
    minimum_separation=5.0,
    targets=None,
    horizontal_speed=2.0,
    vertical_speed=1.0
):

    from .trajectory import shared_gap

    violations = []
    minimum = math.inf
    checked = 0

    for a, b in combinations(states.values(), 2):

        gap = (
            shared_gap(
                a, b, t, targets,
                horizontal_speed,
                vertical_speed
            )
            if targets is not None
            else min_predicted_gap(a, b, t)
        )

        checked += 1
        minimum = min(minimum, gap)

        if gap < minimum_separation:

            violations.append({
                "first": a.id,
                "second": b.id,
                "predicted_gap_m": (
                    gap if math.isfinite(gap)
                    else None
                )
            })

    return {
        "approved": not violations,
        "pairs_checked": checked,
        "minimum_predicted_gap_m": (
            minimum if math.isfinite(minimum)
            else None
        ),
        "violations": violations
    }
