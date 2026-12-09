import asyncio
import time
import json
from pathlib import Path

from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.console import Group

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.swarm.failure_detector import FailureDetector
from backend.app.swarm.role_manager import RoleManager
from backend.app.swarm.role_allocator import RoleAllocator
from backend.app.swarm.role_reintegration import RoleReintegration


def build_candidates(telemetry, states, manager):

    candidates = {}

    for drone_id, agent in telemetry.agents.items():

        candidates[drone_id] = {
            "battery": agent.battery,
            "health": states[drone_id],
            "connectivity": 0.9,
            "workload": 0,
            "telemetry_fresh": (
                agent.connected
                and agent.heartbeat_age() <= 2.0
            ),
            "suitability": {
                role: 0.8
                for role in manager.ROLE_TARGETS
            }
        }

    candidates[10]["suitability"]["RELAY"] = 0.95

    return candidates


async def verify_grounded(telemetry):

    for drone_id, drone in telemetry.drones.items():

        armed, in_air = await asyncio.gather(
            asyncio.wait_for(
                anext(drone.telemetry.armed()), 10
            ),
            asyncio.wait_for(
                anext(drone.telemetry.in_air()), 10
            )
        )

        if armed or in_air:
            raise RuntimeError(
                f"D{drone_id:02d} is armed or airborne"
            )

        print(f"D{drone_id:02d} GROUNDED AND DISARMED")


def dashboard(
    telemetry, states, manager,
    allocator, reintegration, candidates,
    recovery_events
):

    table = Table(
        title="SwarmSim AI - Live Role Recovery"
    )

    table.add_column("Drone")
    table.add_column("Battery")
    table.add_column("Heartbeat")
    table.add_column("Health")
    table.add_column("Assigned Role")
    table.add_column("Flight State")

    for drone_id, agent in telemetry.agents.items():

        state = states[drone_id]

        if state == "HEALTHY":
            color = "green"

        elif state in ("INITIALIZING", "DEGRADED"):
            color = "yellow"

        else:
            color = "red"

        if not candidates[drone_id]["telemetry_fresh"]:
            flight_state = "UNKNOWN"

        elif agent.in_air:
            flight_state = "AIRBORNE"

        elif agent.armed:
            flight_state = "ARMED"

        else:
            flight_state = "GROUNDED"

        table.add_row(
            f"D{drone_id:02d}",
            f"{agent.battery:.1f}%",
            f"{agent.heartbeat_age():.2f}s",
            f"[{color}]{state}[/{color}]",
            manager.get_role(drone_id),
            flight_state
        )

    distribution = allocator.active_distribution(
        candidates
    )

    summary = "\n".join(
        f"{role}: {count}/{manager.ROLE_TARGETS[role]}"
        for role, count in distribution.items()
    )

    summary += (
        f"\n\nRole recoveries: {len(recovery_events)}"
        f"\nRole reintegrations: {len(reintegration.events)}"
    )

    messages = []

    for event in manager.events[-5:]:

        messages.append(
            f"D{event['drone_id']:02d}: "
            f"{event['old_role']} -> "
            f"{event['new_role']} | "
            f"{event['reason']}"
        )

    event_text = "\n".join(messages)

    return Group(
        table,
        Panel(summary, title="Active Role Distribution"),
        Panel(
            event_text or "Waiting for role changes",
            title="Role Transition History"
        )
    )


async def main():

    telemetry = TelemetryManager(10)
    detector = FailureDetector()

    manager = RoleManager()
    manager.initialize()

    allocator = RoleAllocator(manager)

    reintegration = RoleReintegration(
        manager, stability_time=10
    )

    recovery_events = []

    task = asyncio.create_task(telemetry.start())

    try:

        print("Waiting for all ten drones...")

        deadline = time.monotonic() + 180

        while True:

            if task.done():
                await task

            ready = all(
                agent.connected
                and agent.last_heartbeat > 0
                and agent.heartbeat_age() <= 2
                for agent in telemetry.agents.values()
            )

            if ready:
                break

            if time.monotonic() > deadline:
                raise RuntimeError(
                    "Telemetry readiness timeout"
                )

            await asyncio.sleep(0.5)

        await verify_grounded(telemetry)

        print("\nALL TEN DRONES VERIFIED GROUNDED")
        print("FLIGHT COMMANDS DISABLED")
        print("Starting live role monitoring...")

        with Live(refresh_per_second=2) as live:

            while True:

                if task.done():
                    await task

                states = detector.scan(
                    telemetry.agents
                )

                candidates = build_candidates(
                    telemetry, states, manager
                )

                if any(
                    agent.armed or agent.in_air
                    for agent in telemetry.agents.values()
                ):
                    raise RuntimeError(
                        "Unexpected flight state detected"
                    )

                for drone_id, state in states.items():

                    if state not in (
                        "DISCONNECTED", "UNRESPONSIVE"
                    ):
                        continue

                    if drone_id in reintegration.replacements:
                        continue

                    if manager.get_role(drone_id) == "RESERVE":
                        continue

                    result = allocator.replace_failed_role(
                        drone_id, candidates
                    )

                    if result["selected"] is None:
                        continue

                    selected = result["selected"]

                    reintegration.register_replacement(
                        drone_id,
                        selected["drone_id"],
                        selected["role"]
                    )

                    recovery_events.append({
                        "original_drone": drone_id,
                        "replacement_drone": selected["drone_id"],
                        "role": selected["role"],
                        "score": selected["score"],
                        "timestamp": time.time()
                    })

                reintegration.evaluate(candidates)

                live.update(
                    dashboard(
                        telemetry, states, manager,
                        allocator, reintegration,
                        candidates, recovery_events
                    )
                )

                await asyncio.sleep(0.5)

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )

        report = {
            "experiment": "live_role_recovery",
            "health_transitions": detector.events,
            "role_transitions": manager.events,
            "recovery_events": recovery_events,
            "reintegration_events": reintegration.events,
            "final_roles": manager.roles,
            "summary": {
                "total_recoveries": len(recovery_events),
                "total_reintegrations": len(
                    reintegration.events
                )
            }
        }

        Path("experiments").mkdir(exist_ok=True)

        filename = (
            f"experiments/live_role_recovery_"
            f"{time.time_ns()}.json"
        )

        with open(filename, "w") as file:
            json.dump(report, file, indent=2)

        print("\nFINAL ROLE RECOVERY SUMMARY")
        print("Role recoveries:", len(recovery_events))
        print(
            "Role reintegrations:",
            len(reintegration.events)
        )
        print("Report:", filename)


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("Role monitoring stopped safely.")
