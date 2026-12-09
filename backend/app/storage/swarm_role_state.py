"""JSON role checkpoints for the lightweight mission engine."""

import json
import math


def capture(engine):
    c = engine.role_controller
    r = c.reintegration

    return json.loads(json.dumps(dict(
        version=1,
        clock=engine.sim.simulation_time,
        roles=c.manager.roles,
        manager_events=c.manager.events,
        workloads=c.workloads,
        unresolved=c.unresolved,
        events=c.events,
        recovery_count=c.recovery_count,
        reintegration_count=c.reintegration_count,
        replacements=r.replacements,
        healthy_since=r.healthy_since,
        reintegration_events=r.events,
        stability_time=r.stability_time,
        weights=c.allocator.weights
    ), allow_nan=False))


def restore(engine, payload):
    """Validate before mutation; restore without moving drones."""

    c = engine.role_controller
    r = c.reintegration
    ids = set(engine.sim.states)
    allowed = set(c.manager.ROLE_TARGETS)

    def require(ok):
        if not ok:
            raise ValueError("Invalid role checkpoint")

    def number(v):
        require(
            type(v) in (int, float)
            and math.isfinite(v)
            and v >= 0
        )
        return v

    def keyed(name, full=False):
        d = p[name]
        require(
            isinstance(d, dict)
            and set(d) <= {str(i) for i in ids}
        )
        result = {int(k): v for k, v in d.items()}
        require(not full or set(result) == ids)
        return result

    try:
        p = json.loads(json.dumps(payload, allow_nan=False))

        require(
            p["version"] == 1
            and number(p["clock"]) == engine.sim.simulation_time
        )

        roles = keyed("roles", True)
        workloads = keyed("workloads", True)
        unresolved = keyed("unresolved")
        replacements = keyed("replacements")
        timers = keyed("healthy_since")

        require(all(v in allowed for v in roles.values()))
        require(all(v == roles[k] for k, v in unresolved.items()))

        for v in workloads.values():
            number(v)

        used = set()

        for original, rec in replacements.items():
            require(set(rec) == {"replacement", "role"})

            replacement = rec["replacement"]
            role = rec["role"]

            require(
                type(replacement) is int
                and replacement in ids
                and replacement != original
            )

            require(
                replacement not in used
                and replacement not in replacements
            )

            require(
                role != "RESERVE"
                and roles[original] == roles[replacement] == role
            )

            used.add(replacement)

        require(set(timers) <= set(replacements))

        for k, v in timers.items():
            require(
                number(v) <= p["clock"]
                and not engine.sim.states[k].failed
                and engine.sim.states[k].battery >= 30
            )

        require(
            p["stability_time"] == r.stability_time
            and p["weights"] == c.allocator.weights
        )

        for name in (
            "events",
            "manager_events",
            "reintegration_events"
        ):
            require(
                isinstance(p[name], list)
                and all(isinstance(v, dict) for v in p[name])
            )

        for name in ("recovery_count", "reintegration_count"):
            require(type(p[name]) is int and p[name] >= 0)

        require(
            p["recovery_count"] - p["reintegration_count"]
            == len(replacements)
        )

        require(
            p["reintegration_count"]
            == len(p["reintegration_events"])
        )

    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Invalid role checkpoint") from exc

    c.manager.roles = roles
    c.manager.events = p["manager_events"]
    c.workloads = workloads
    c.unresolved = unresolved
    c.events = p["events"]
    c.recovery_count = p["recovery_count"]
    c.reintegration_count = p["reintegration_count"]

    r.replacements = replacements
    r.healthy_since = timers
    r.events = p["reintegration_events"]

    c.publish_roles()
