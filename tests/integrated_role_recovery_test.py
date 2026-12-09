import json
import time

from pathlib import Path

from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)

from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)


started = time.monotonic()


def create_engine():

    return UnifiedMissionEngine(
        CoordinateConverter(
            47.3979709,
            8.5461636
        ),
        reference_altitude=488.218
    )


engine = create_engine()

controller = engine.role_controller

results = []
history = []


def passed(name):

    results.append({
        "test": name,
        "passed": True
    })

    print("PASSED:", name)


def capture(label):

    metrics = controller.metrics()

    history.append({
        "phase": label,
        "simulation_time_s":
            engine.sim.simulation_time,
        "minimum_separation_m":
            engine.sim.minimum_separation(),
        "roles": metrics
    })

    print(
        f"{label} | "
        f"Time: {engine.sim.simulation_time:.2f}s | "
        f"D06: {engine.sim.agents[6].task} | "
        f"D10: {engine.sim.agents[10].role}"
    )

    return metrics


print("=" * 60)
print("SWARMSIM AI - INTEGRATED ROLE RECOVERY")
print("=" * 60)


# TEST 1: INITIAL ROLE DISTRIBUTION

initial = capture("INITIAL")

assert initial["healthy_drones"] == 10

assert initial["active_distribution"] == (
    controller.manager.ROLE_TARGETS
)

passed("Initial six-role distribution")


# TEST 2: COORDINATED TAKEOFF

engine.preflight()
engine.takeoff()

assert engine.phase == "MAPPING"

assert all(
    state.armed
    and abs(state.altitude - 10.0) < 0.001
    for state in engine.sim.states.values()
)

passed("Ten-drone airborne initialization")


# TEST 3: INJECT RELAY FAILURE

engine.sim.inject_failure(6)

assert engine.sim.states[6].failed

assert not engine.sim.agents[6].connected

failure_time = engine.sim.simulation_time

passed("Controlled airborne relay failure")


# TEST 4: AUTOMATIC ROLE REPLACEMENT

engine.step(0.1)

metrics = capture("RELAY_FAILURE")

assert controller.manager.get_role(10) == "RELAY"

assert engine.sim.agents[6].task == "UNAVAILABLE"

assert metrics["role_recoveries"] == 1

assert metrics["active_distribution"]["RELAY"] == 1

assert metrics["role_deficits"]["RESERVE"] == 1

assert metrics["healthy_drones"] == 9

assert metrics["pending_reintegrations"][6][
    "replacement"
] == 10

recovery_delay = (
    engine.sim.simulation_time - failure_time
)

print(
    "Role recovery delay:",
    recovery_delay
)

passed("Automatic reserve promotion")


# TEST 5: NO DUPLICATE REPLACEMENTS

for _ in range(20):

    engine.step(0.1)

assert controller.recovery_count == 1

assert controller.manager.get_role(10) == "RELAY"

passed("Repeated evaluation without duplicate recovery")


# TEST 6: DEGRADED FLEET SAFETY

assert engine.safety_check()["approved"]

assert engine.mesh.metrics()["online_drones"] == 9

assert engine.mesh.metrics()["connected"]

assert engine.sim.minimum_separation() >= 5.0

passed("Remaining fleet separation and connectivity")


# TEST 7: RESTORE ORIGINAL RELAY

engine.sim.restore(6)

engine.step(0.1)

restoration_time = engine.sim.simulation_time

metrics = capture("RELAY_RESTORED")

assert metrics["healthy_drones"] == 10

assert engine.sim.agents[6].task == (
    "RECOVERY_STABILIZATION"
)

assert controller.manager.get_role(10) == "RELAY"

assert metrics["active_distribution"]["RELAY"] == 1

passed("Recovered drone enters stabilization")


# TEST 8: PREMATURE REINTEGRATION PREVENTION

for _ in range(50):

    engine.step(0.1)

metrics = capture("STABILIZING")

assert controller.reintegration_count == 0

assert controller.manager.get_role(10) == "RELAY"

assert 6 in metrics["pending_reintegrations"]

passed("Premature reintegration prevented")


# TEST 9: AUTOMATIC REINTEGRATION

engine.wait_until(
    lambda: controller.reintegration_count == 1,
    timeout=15.0
)

metrics = capture("REINTEGRATED")

reintegration_delay = (
    engine.sim.simulation_time - restoration_time
)

assert reintegration_delay >= 10.0 - 1e-6

assert controller.manager.get_role(6) == "RELAY"

assert controller.manager.get_role(10) == "RESERVE"

assert engine.sim.agents[6].task == (
    "MAINTAIN_CONNECTIVITY"
)

assert engine.sim.agents[10].task == "STANDBY"

assert metrics["pending_reintegrations"] == {}

assert metrics["active_distribution"] == (
    controller.manager.ROLE_TARGETS
)

assert all(
    value == 0
    for value in metrics["role_deficits"].values()
)

print(
    "Reintegration delay:",
    reintegration_delay
)

passed("Automatic stable role reintegration")


# TEST 10: MISSION EVENT LOGGING

recovery_events = [
    event
    for event in engine.events
    if event["event"] == "ROLE_RECOVERED"
]

reintegration_events = [
    event
    for event in engine.events
    if event["event"] == "ROLE_REINTEGRATED"
]

assert len(recovery_events) == 1

assert len(reintegration_events) == 1

assert recovery_events[0]["details"][
    "replacement_drone"
] == 10

assert reintegration_events[0]["details"][
    "original_drone"
] == 6

passed("Role recovery mission event logging")


# TEST 11: COORDINATED LANDING

engine.land()

assert engine.phase == "COMPLETED"

assert all(
    not state.armed
    and not state.failed
    and state.altitude <= 0.001
    for state in engine.sim.states.values()
)

assert engine.minimum_observed_separation >= 5.0

passed("Post-recovery landing and disarming")


# TEST 12: LOW BATTERY REPLACEMENT REJECTION

battery_engine = create_engine()

battery_engine.sim.states[10].battery = 20.0

battery_engine.sim.inject_failure(6)

battery_engine.evaluate_roles()

battery_metrics = (
    battery_engine.role_controller.metrics()
)

assert battery_metrics["role_recoveries"] == 0

assert battery_metrics["unresolved_roles"][6] == "RELAY"

assert battery_metrics["role_deficits"]["RELAY"] == 1

assert battery_engine.role_controller.manager.get_role(
    10
) == "RESERVE"

passed("Low battery reserve rejection")


# TEST 13: DEFERRED RECOVERY RETRY

battery_engine.sim.states[10].battery = 80.0

battery_engine.evaluate_roles()

battery_metrics = (
    battery_engine.role_controller.metrics()
)

assert battery_metrics["role_recoveries"] == 1

assert battery_metrics["unresolved_roles"] == {}

assert battery_engine.role_controller.manager.get_role(
    10
) == "RELAY"

passed("Deferred recovery after reserve eligibility")


# TEST 14: MULTIPLE FAILURE LIMITATION

multi_engine = create_engine()

multi_engine.sim.inject_failure(6)

multi_engine.evaluate_roles()

multi_engine.sim.inject_failure(4)

multi_engine.evaluate_roles()

multi_metrics = (
    multi_engine.role_controller.metrics()
)

assert multi_metrics["role_recoveries"] == 1

assert multi_metrics["unresolved_roles"][4] == "MAPPER"

assert multi_metrics["role_deficits"]["MAPPER"] == 1

assert multi_metrics["healthy_drones"] == 8

passed("Multiple failure deficit reporting")


# TEST 15: WORKLOAD-AWARE UTILITY

candidate = {
    "battery": 90.0,
    "suitability": {
        "RELAY": 0.9
    },
    "connectivity": 0.8,
    "workload": 0.0
}

idle_utility = (
    controller.allocator.calculate_utility(
        candidate,
        "RELAY"
    )
)

candidate["workload"] = 5.0

busy_utility = (
    controller.allocator.calculate_utility(
        candidate,
        "RELAY"
    )
)

assert idle_utility > busy_utility

print("Idle candidate utility:", idle_utility)
print("Busy candidate utility:", busy_utility)

passed("Workload-aware role utility")


# GENERATE EXPERIMENT REPORT

report = {
    "status": "ALL_TESTS_PASSED",
    "backend": "LIGHTWEIGHT_KINEMATIC",
    "tests_passed": len(results),
    "mission_status": engine.phase,
    "drone_count": 10,
    "role_recovery_delay_s": recovery_delay,
    "reintegration_delay_s": reintegration_delay,
    "minimum_separation_m":
        engine.minimum_observed_separation,
    "role_metrics": controller.metrics(),
    "low_battery_recovery": battery_metrics,
    "multiple_failure_metrics": multi_metrics,
    "utility_comparison": {
        "idle": idle_utility,
        "busy": busy_utility
    },
    "history": history,
    "mission": engine.snapshot(),
    "execution_time_s": time.monotonic() - started,
    "tests": results
}

Path("data").mkdir(exist_ok=True)

Path(
    "data/integrated_role_recovery_report.json"
).write_text(
    json.dumps(
        report,
        indent=2,
        allow_nan=False
    )
)

print("\n" + "=" * 60)
print("ALL FIFTEEN INTEGRATED ROLE TESTS PASSED")
print("=" * 60)

print("Mission status:", engine.phase)
print("Drones landed and disarmed: 10/10")
print("Automatic role recoveries:", controller.recovery_count)
print("Automatic reintegrations:", controller.reintegration_count)
print("Role recovery delay:", recovery_delay)
print("Reintegration delay:", reintegration_delay)
print("Final role distribution:", controller.active_distribution())
print("Final role deficits:", controller.metrics()["role_deficits"])
print("Minimum separation:", engine.minimum_observed_separation)
print("Execution time:", report["execution_time_s"])
print("Report: data/integrated_role_recovery_report.json")
print("NO PX4 OR GAZEBO FLIGHT COMMANDS EXECUTED")
