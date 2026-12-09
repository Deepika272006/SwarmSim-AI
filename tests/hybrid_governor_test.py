from dataclasses import replace

from backend.app.hybrid.core.contracts import (
    DroneState, Phase, Cmd, Denial, REQUIRED
)

from backend.app.hybrid.core.registry import (
    StateRegistry
)

from backend.app.hybrid.safety.governor import (
    SafetyGovernor, Authorization
)

from backend.app.simulation.lightweight_simulator import (
    SPAWN_POSITIONS
)


T = 1000.0

registry = StateRegistry(3)

states = []

for i, (north, east) in SPAWN_POSITIONS.items():

    states.append(
        DroneState(
            id=f"D{i:02d}",
            backend="px4" if i <= 3 else "lite",
            pos=(east, north, 0),
            vel=(0,0,0),
            battery=90,
            armed=False,
            in_air=False,
            phase=(
                Phase.PREFLIGHT if i == 1
                else Phase.GROUNDED
            ),
            rx={s:T-0.05 for s in REQUIRED}
        )
    )

registry.publish_many(states)

governor = SafetyGovernor(registry)

cmd = Cmd("D01", "TAKEOFF", (2.5,8.5,10))

auth = governor.authorize(cmd, 1.0, T)

assert isinstance(auth, Authorization), auth

print("PASS: Safe takeoff authorized")

assert governor.consume(auth, T+0.1)
assert not governor.consume(auth, T+0.2)

print("PASS: Authorization cannot be reused")

auth = governor.authorize(cmd, 1.0, T)

assert not governor.consume(auth, T+1)

print("PASS: Expired authorization rejected")

assert isinstance(
    governor.authorize(cmd, 0.4, T),
    Denial
)

print("PASS: Low RTF rejected")

assert isinstance(
    governor.authorize(cmd, 1.0, T+3),
    Denial
)

print("PASS: Stale telemetry rejected")

assert isinstance(
    governor.authorize(
        Cmd("D01","INVALID"), 1.0,T
    ),
    Denial
)

print("PASS: Unknown command rejected")

assert isinstance(
    governor.authorize(
        Cmd("D01","TAKEOFF",(2.5,8.5,100)),
        1.0,T
    ),
    Denial
)

print("PASS: Altitude violation rejected")

assert isinstance(
    governor.authorize(
        Cmd("D01","GOTO",(20,20,10)),
        1.0,T
    ),
    Denial
)

print("PASS: Illegal flight phase rejected")

auth = governor.authorize(cmd,1.0,T)

registry.publish_many(states)

assert not governor.consume(auth,T+0.1)

print("PASS: Changed state invalidates authorization")

_, current = registry.snapshot()

a = replace(
    current["D01"],
    pos=(10,10,10),
    armed=True,
    in_air=True,
    phase=Phase.NAVIGATION
)

b = replace(
    current["D04"],
    pos=(20,10,10),
    armed=True,
    in_air=True,
    phase=Phase.HOLD
)

registry.publish_many([a,b])

denial = governor.authorize(
    Cmd("D01","GOTO",(30,10,10)),
    1.0,T
)

assert isinstance(denial,Denial)

assert any(
    "D01/D04" in reason
    for reason in denial.reasons
), denial

print("PASS: Cross-backend collision command rejected")

governor.abort()

assert isinstance(
    governor.authorize(cmd,1.0,T),
    Denial
)

print("PASS: Safety abort latch")

print()
print("ALL SAFETY GOVERNOR TESTS PASSED")
