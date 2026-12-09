from copy import deepcopy

from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)


def main():

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            "RECOVERY-STATS",
            max_cycles=3,
            enable_checkpoints=False,
            enable_network_healing=False
        ),
        approve_recovery=lambda request: True
    )

    mission = orchestrator.mission
    engine = mission.engine

    original_step = engine.step
    original_recover = mission.recovery.recover

    tracking = {
        "steps": 0,
        "injected": False,
        "transferred": False,
        "before": None
    }

    def step(dt):

        if (
            engine.phase == "EXPLORATION"
            and mission.executor.running
            and not tracking["injected"]
        ):

            tracking["steps"] += 1

            if tracking["steps"] == 40:

                engine.sim.inject_failure(6)

                tracking["injected"] = True

                print("INJECTED FAILURE: D06", flush=True)

        return original_step(dt)

    def recover(executor, plan, result):

        before = deepcopy(executor.stats)

        fresh = original_recover(
            executor, plan, result
        )

        if fresh is not None:

            assert fresh is not executor
            print("PASS: replacement executor created")

            assert fresh.stats == before
            print("PASS: all primary statistics transferred")

            assert fresh.stats is not executor.stats
            print("PASS: independent statistics storage")

            assert 6 in fresh.isolated
            print("PASS: failed drone remains isolated")

            tracking["before"] = before
            tracking["transferred"] = True

        return fresh

    engine.step = step
    mission.recovery.recover = recover

    report = orchestrator.run()

    assert tracking["injected"]
    print("PASS: failure injection completed")

    assert tracking["transferred"]
    print("PASS: recovery statistics transfer verified")

    final = mission.executor.stats
    before = tracking["before"]

    assert final["execution_requests"] > (
        before["execution_requests"]
    )
    print("PASS: execution counters continue")

    assert final["completed_tasks"] > (
        before["completed_tasks"]
    )
    print("PASS: completed tasks accumulate")

    assert final["distance_travelled_m"] > (
        before["distance_travelled_m"]
    )
    print("PASS: travelled distance accumulates")

    assert report["minimum_separation_m"] >= 5.0
    print("PASS: minimum separation maintained")

    assert report["healthy_landing_verified"]
    print("PASS: healthy drones landed safely")

    print("\nSTATISTICS BEFORE RECOVERY:", before)
    print("FINAL STATISTICS:", final)

    print("\nALL 11 RECOVERY STATISTICS TRANSFER TESTS PASSED")


if __name__ == "__main__":
    main()
