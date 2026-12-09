from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)
from backend.app.storage.swarm_mission_progress import (
    MissionProgress
)
from backend.app.storage.swarm_state_serializer import (
    capture, restore
)
from backend.app.storage.recovery_task_state import replan


def positions(engine):

    return {
        d: (s.north, s.east, s.altitude)
        for d, s in engine.sim.states.items()
    }


def main():

    orchestrator = UnifiedMissionOrchestrator(
        MissionConfiguration(
            "ROUTE-REPLAN",
            enable_checkpoints=False
        )
    )

    mission = orchestrator.mission
    engine = mission.engine

    engine.preflight()
    engine.takeoff()
    engine.scan_swarm()
    engine.step(0.1)
    engine.transition("EXPLORATION")
    engine.step(0.1)

    mission.started = True

    controller = engine.exploration_controller

    drones = controller.get_drones()

    plans = {
        d["drone_id"]: controller.generator.plan(
            engine.maps[d["drone_id"]], d
        )
        for d in drones
        if controller.allocator.eligibility_reason(
            d
        ) is None
    }

    allocation = (
        mission.executor.feasibility_allocator.allocate(
            drones, plans
        )
    )

    routes = allocation["routes"]

    assert routes, "No feasible routes generated"

    print("PASS: real feasible exploration routes generated")
    print("AVAILABLE ROUTES:", len(routes))

    selected = None
    rejected = []

    for candidate in routes:

        schedule = mission.executor.coordinator.coordinate(
            engine, [candidate]
        )

        print(
            "CANDIDATE:",
            candidate["drone_id"],
            candidate["target_key"],
            schedule["status"],
            schedule.get("reason"),
            flush=True
        )

        if (
            schedule["status"] == "SCHEDULE_APPROVED"
            and candidate["drone_id"]
            in schedule["scheduled_drones"]
        ):
            if selected is None:
                selected = candidate

        else:
            rejected.append({
                "drone_id": candidate["drone_id"],
                "target_key": candidate["target_key"],
                "reason": schedule.get("reason")
            })

    print("REJECTED CANDIDATES:", rejected)

    assert selected is not None, (
        "No individually schedulable candidate"
    )

    print(
        "SELECTED SAFE CANDIDATE:",
        selected["drone_id"],
        selected["target_key"]
    )

    mission.executor.priority_routes = [selected]

    progress = MissionProgress(
        started_at=0.0,
        initial_coverage=mission.coverage()
    )

    state = capture(mission, progress)

    assert len(state["pending_recovery_tasks"]) == 1

    print("PASS: real task intent captured")

    restored, progress = restore(state)

    assert restored.executor.priority_routes == []

    print("PASS: old trajectory not restored")

    before = positions(restored.engine)

    clock = restored.engine.sim.simulation_time

    regenerated, outcomes = replan(
        restored,
        restored.pending_recovery_tasks
    )

    print("REPLANNING OUTCOMES:", outcomes)

    assert len(regenerated) == 1
    assert outcomes[0]["status"] == "REPLANNED"

    print("PASS: fresh safe route generated")

    route = regenerated[0]
    task = restored.pending_recovery_tasks[0]

    assert route["drone_id"] == task["drone_id"]
    assert route["target_key"] == task["target_key"]

    print("PASS: recovery assignment identity preserved")

    assert route["execution_approved"] is False

    print("PASS: movement authorization not inherited")

    schedule = restored.executor.coordinator.coordinate(
        restored.engine, regenerated
    )

    print("\nCOORDINATION DIAGNOSTICS:", flush=True)

    for key, value in schedule.items():
        if key != "trajectories":
            print(f"{key}: {value}", flush=True)

    print("\nREGENERATED ROUTE:", route, flush=True)

    assert schedule["status"] == "SCHEDULE_APPROVED", (
        schedule.get("reason", "Unknown rejection")
    )

    print("PASS: regenerated route passes coordination")

    assert schedule["minimum_separation_m"] >= 5.0

    print("PASS: predicted separation maintained")

    assert positions(restored.engine) == before
    assert restored.engine.sim.simulation_time == clock

    print("PASS: replanning caused no movement")

    assert restored.stationary()
    assert not restored.executor.runtime_monitor.latched

    print("PASS: restored swarm remains safe")

    print("\nREGENERATED ROUTE REPORT")
    print("Drone:", route["drone_id"])
    print("Target:", route["target_key"])
    print("Distance:", route["distance_m"])
    print("Schedule:", schedule["status"])
    print(
        "Minimum separation:",
        schedule["minimum_separation_m"]
    )

    print("\nALL 10 ROUTE REGENERATION TESTS PASSED")


if __name__ == "__main__":
    main()
