import asyncio
import time
from rich.live import Live
from rich.table import Table
from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.swarm.failure_detector import FailureDetector


def create_table(manager, detector):
    table = Table(title="SwarmSim AI - Failure Detection")

    table.add_column("Drone")
    table.add_column("Connection")
    table.add_column("Battery")
    table.add_column("Heartbeat Age")
    table.add_column("Health")

    states = detector.scan(manager.agents)

    colors = {
        "HEALTHY": "green",
        "DEGRADED": "yellow",
        "UNRESPONSIVE": "red",
        "DISCONNECTED": "red",
        "OFFLINE": "red",
        "INITIALIZING": "cyan"
    }

    for agent in manager.agents.values():

        state = states[agent.drone_id]
        color = colors.get(state, "white")

        table.add_row(
            f"D{agent.drone_id:02d}",
            "ONLINE" if agent.connected else "OFFLINE",
            f"{agent.battery:.1f}%",
            f"{agent.heartbeat_age():.2f} s",
            f"[{color}]{state}[/{color}]"
        )

    return table


async def main():

    manager = TelemetryManager(10)
    detector = FailureDetector()

    task = asyncio.create_task(manager.start())

    try:
        with Live(
            create_table(manager, detector),
            refresh_per_second=2
        ) as live:

            while True:

                if task.done():
                    await task

                live.update(
                    create_table(manager, detector)
                )

                await asyncio.sleep(0.5)

    finally:
        task.cancel()
        await asyncio.gather(
            task, return_exceptions=True
        )

        print("\nHEALTH TRANSITION EVENTS")

        for event in detector.events:
            print(event)


if __name__ == "__main__":
    asyncio.run(main())
