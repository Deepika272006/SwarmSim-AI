from copy import deepcopy

from backend.app.storage.swarm_role_state import capture, restore
from backend.app.mission.unified_mission_engine import UnifiedMissionEngine
from backend.app.mission.coordinate_converter import CoordinateConverter


def new():
    e = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        488.218,
        continuous_mode=True,
        autonomous_exploration=True
    )
    e.sim.simulation_time = 5
    return e


def main():
    e = new()
    c = e.role_controller

    c.manager.switch_role(10, "SCOUT", "Test replacement")
    c.reintegration.register_replacement(1, 10, "SCOUT")

    c.recovery_count = 1
    c.reintegration.healthy_since[1] = 2

    c.set_workload(10, 3)
    c.publish_roles()

    s = capture(e)

    t = new()
    restore(t, s)

    assert capture(t) == s
    assert t.sim.agents[1].task == "RECOVERY_STABILIZATION"

    print("PASS: role and replacement round trip")

    t.sim.simulation_time = 11
    t.role_controller.evaluate()

    assert t.role_controller.reintegration_count == 0

    t.sim.simulation_time = 12
    t.role_controller.evaluate()

    assert t.role_controller.reintegration_count == 1
    assert t.sim.agents[10].role == "RESERVE"

    print("PASS: remaining stabilization time preserved")

    cases = [
        (
            "missing role",
            lambda p: p["roles"].pop("1")
        ),
        (
            "invalid workload",
            lambda p: p["workloads"].update({"1": -1})
        ),
        (
            "self replacement",
            lambda p: p["replacements"]["1"].update(replacement=1)
        ),
        (
            "future timer",
            lambda p: p["healthy_since"].update({"1": 6})
        ),
        (
            "clock mismatch",
            lambda p: p.update(clock=4)
        )
    ]

    for name, mutate in cases:
        t = new()
        before = capture(t)
        q = deepcopy(s)
        mutate(q)

        try:
            restore(t, q)

        except ValueError:
            assert capture(t) == before
            print("PASS:", name, "rejected atomically")

        else:
            raise AssertionError(name)

    print("ALL 7 ROLE STATE TESTS PASSED")


if __name__ == "__main__":
    main()
