import math

from backend.app.hybrid.core.contracts import (
    DroneState,
    Phase,
    REQUIRED,
    px4_local_to_world
)

from backend.app.hybrid.core.registry import (
    StateRegistry
)

from backend.app.hybrid.core.prediction import (
    closest_approach,
    min_predicted_gap,
    evaluate_swarm
)

from backend.app.simulation.lightweight_simulator import (
    SPAWN_POSITIONS
)


T = 1000.0


def state(i, pos, vel=(0,0,0), age=0.1):

    return DroneState(
        id=f"D{i:02d}",
        backend="px4" if i <= 3 else "lite",
        pos=pos,
        vel=vel,
        battery=90,
        armed=False,
        in_air=False,
        phase=Phase.GROUNDED,
        rx={s: T-age for s in REQUIRED}
    )


assert px4_local_to_world(
    (2,3,-5), (10,0,0)
) == (13,2,5)

print("PASS: Coordinate transformation")


a = state(1, (0,0,10))

assert a.fresh(T)

assert not state(
    1, (0,0,10), age=3
).fresh(T)

assert not state(
    1, (0,0,10), age=-1
).fresh(T)

print("PASS: Telemetry freshness validation")


try:
    a.rx["position"] = T
except TypeError:
    pass
else:
    raise AssertionError("Mutable snapshot")

print("PASS: Immutable telemetry timestamps")


registry = StateRegistry(px4_count=3)

registry.publish_many([
    state(i, (east, north, 0))
    for i, (north, east)
    in SPAWN_POSITIONS.items()
])

assert registry.complete()

revision, states = registry.snapshot()

assert len(states) == 10

assert sum(
    s.backend == "px4"
    for s in states.values()
) == 3

assert sum(
    s.backend == "lite"
    for s in states.values()
) == 7

print("PASS: Ten-drone unified registry")


assert all(
    registry.freshness_report(T).values()
)

assert not any(
    registry.freshness_report(T+3).values()
)

print("PASS: Cached telemetry becomes stale")


distance, t = closest_approach(
    (0,0,10), (2,0,0),
    (10,0,10), (-2,0,0)
)

assert abs(distance) < 1e-9
assert abs(t-2.5) < 1e-9

print("PASS: Continuous collision prediction")


result = evaluate_swarm(states, T)

assert result["pairs_checked"] == 45
assert result["approved"], result

print("PASS: All 45 spawn pairs safe")


a = state(1, (0,0,10), (2,0,0))
b = state(4, (10,0,10), (-2,0,0))

assert min_predicted_gap(a,b,T) < 5

print("PASS: Cross-backend collision detected")


b = state(4, (10,0,10), age=5)

assert min_predicted_gap(a,b,T) < 5

print("PASS: Stale drone uncertainty")


print()
print("================================")
print("ALL HYBRID CORE TESTS PASSED")
print("================================")
