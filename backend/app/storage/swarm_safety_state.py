"""Persistent runtime safety state for the lightweight simulator."""

import json
import math


def capture(monitor):
    return json.loads(json.dumps({
        "version": 1,
        "clock": monitor.engine.sim.simulation_time,
        "latched": monitor.latched,
        "isolated": sorted(monitor.isolated),
        "events": monitor.events,
        "stats": monitor.stats,
        "minimum_predicted": monitor.minimum_predicted,
        "tracking_tolerance": monitor.tracking_tolerance,
        "movable_roles": list(monitor.movable_roles)
    }, allow_nan=False))


def restore(monitor, payload):
    """Restore safety history without issuing movement commands."""

    def require(ok):
        if not ok:
            raise ValueError("Invalid safety checkpoint")

    try:
        p = json.loads(json.dumps(payload, allow_nan=False))

        require(p["version"] == 1)
        require(p["clock"] == monitor.engine.sim.simulation_time)
        require(type(p["latched"]) is bool)

        # Never clear an existing emergency latch.
        require(not monitor.latched or p["latched"])

        ids = set(monitor.engine.sim.states)
        isolated = p["isolated"]

        require(isinstance(isolated, list))
        require(all(type(d) is int and d in ids for d in isolated))
        require(len(set(isolated)) == len(isolated))
        require(set(monitor.isolated) <= set(isolated))

        require(all(
            monitor.engine.sim.states[d].failed
            for d in isolated
        ))

        stats = p["stats"]

        require(set(stats) == set(monitor.stats))
        require(all(
            type(v) is int and v >= 0
            for v in stats.values()
        ))

        events = p["events"]

        require(isinstance(events, list))
        require(all(isinstance(e, dict) for e in events))
        require(stats["emergency_holds"] == len(events))
        require(stats["emergency_holds"] == int(p["latched"]))

        minimum = p["minimum_predicted"]

        require(
            minimum is None or (
                type(minimum) in (int, float)
                and math.isfinite(minimum)
                and minimum >= monitor.engine.minimum_separation
            )
        )

        require(
            p["tracking_tolerance"]
            == monitor.tracking_tolerance
        )

        # Do not restore temporary relay movement privileges.
        require(p["movable_roles"] == ["SCOUT", "MAPPER"])

    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Invalid safety checkpoint") from exc

    monitor.latched = p["latched"]
    monitor.isolated = frozenset(isolated)
    monitor.events = events
    monitor.stats = stats
    monitor.minimum_predicted = minimum
    monitor.movable_roles = ("SCOUT", "MAPPER")
