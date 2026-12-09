from backend.app.swarm.experiment_logger import ExperimentLogger
import asyncio
from rich.live import Live
from rich.table import Table
from rich.console import Group
from rich.panel import Panel

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.swarm.failure_detector import FailureDetector
from backend.app.swarm.recovery_manager import RecoveryManager
from backend.app.swarm.reintegration_manager import ReintegrationManager


def create_dashboard(manager, detector, recovery, reintegration):

    states = detector.scan(manager.agents)
    recovery.recover(manager.agents, states)
    reintegration.rebalance(states, recovery)

    table = Table(title="SwarmSim AI - Self-Healing Swarm")

    table.add_column("Drone")
    table.add_column("Battery")
    table.add_column("Heartbeat")
    table.add_column("Health")
    table.add_column("Assigned Tasks")

    healthy_count = 0
    active_tasks = 0

    for agent in manager.agents.values():

        drone_id = agent.drone_id
        state = states[drone_id]
        tasks = recovery.assignments[drone_id]

        if state == "HEALTHY":
            color = "green"
            healthy_count += 1
            active_tasks += len(tasks)

        elif state in ["DEGRADED", "INITIALIZING"]:
            color = "yellow"

        else:
            color = "red"

        table.add_row(
            f"D{drone_id:02d}",
            f"{agent.battery:.1f}%",
            f"{agent.heartbeat_age():.2f}s",
            f"[{color}]{state}[/{color}]",
            ", ".join(tasks) if tasks else "-"
        )

    summary = (
        f"Healthy drones: {healthy_count}/10\n"
        f"Tasks assigned to healthy drones: {active_tasks}/10\n"
        f"Recovery events: {len(recovery.recovery_events)}\n"
        f"Reintegration events: {len(reintegration.events)}"
    )

    events = []

    for event in recovery.recovery_events[-5:]:

        events.append(
            f"D{event['failed_drone']:02d} unavailable | "
            f"{event['task']} transferred to "
            f"D{event['replacement_drone']:02d}"
        )

    event_text = "\n".join(events) if events else "No failures detected"

    return Group(
        table,
        Panel(summary, title="Swarm Performance"),
        Panel(event_text, title="Self-Healing Events")
    )


async def main():

    manager = TelemetryManager(10)
    detector = FailureDetector()
    recovery = RecoveryManager()
    reintegration = ReintegrationManager()

    task = asyncio.create_task(manager.start())

    try:

        with Live(
            create_dashboard(manager, detector, recovery, reintegration),
            refresh_per_second=2
        ) as live:

            while True:

                if task.done():
                    await task

                live.update(
                    create_dashboard(
                        manager,
                        detector,
                        recovery,
                        reintegration
                    )
                )

                await asyncio.sleep(0.5)

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        ExperimentLogger().save(detector, recovery, reintegration)

        print("\nRECOVERY EVENT HISTORY")

        for event in recovery.recovery_events:
            print(event)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Experiment completed. Dashboard stopped safely.")
