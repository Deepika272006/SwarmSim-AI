"""Safety validation for stationary recovery continuation."""

import math


def validate_recovery_resume(mission):

    engine = mission.engine
    executor = mission.executor
    states = engine.sim.states

    failed = {
        d for d, s in states.items() if s.failed
    }

    isolated = set(executor.isolated)

    if engine.phase != "EXPLORATION":
        raise RuntimeError("Invalid continuation phase")

    if executor.running:
        raise RuntimeError("Executor already running")

    if executor.runtime_monitor.latched:
        raise RuntimeError("Safety latch active")

    if failed != isolated:
        raise RuntimeError("Failure isolation mismatch")

    if isolated != set(executor.runtime_monitor.isolated):
        raise RuntimeError("Safety isolation mismatch")

    if not mission.stationary():
        raise RuntimeError("Swarm is moving")

    if not set(states) - failed:
        raise RuntimeError("No healthy drones available")

    for drone_id, state in states.items():

        values = (
            state.north,
            state.east,
            state.altitude,
            state.battery,
            state.velocity_north,
            state.velocity_east,
            state.velocity_down
        )

        if not all(math.isfinite(v) for v in values):
            raise RuntimeError("Nonfinite drone state")

        if drone_id in failed:

            if any(abs(v) > 1e-6 for v in values[4:]):
                raise RuntimeError("Failed drone is moving")

            if any(
                abs(a - b) > 1e-6
                for a, b in (
                    (state.north, state.target_north),
                    (state.east, state.target_east),
                    (state.altitude, state.target_altitude)
                )
            ):
                raise RuntimeError("Failed drone has active target")

        elif (
            not state.armed
            or state.landing
            or state.altitude < 5
            or state.battery < 30
        ):
            raise RuntimeError("Healthy drone not ready")

    if failed:

        history = mission.recovery.history

        if not history:
            raise RuntimeError("Recovery history missing")

        last = history[-1]

        if (
            last.get("approved") is not True
            or last.get("verified") is not True
            or not last.get("checks")
            or not all(
                v is True for v in last["checks"].values()
            )
            or set(last.get("failed_drones", [])) != failed
        ):
            raise RuntimeError("Recovery approval invalid")

    engine.require_safe()

    return {
        "failed_drones": sorted(failed),
        "isolated_drones": sorted(isolated),
        "healthy_drones": sorted(set(states) - failed),
        "stationary": True,
        "safety_latched": False,
        "recovery_verified": bool(failed),
        "minimum_separation_m":
            engine.sim.minimum_separation()
    }
