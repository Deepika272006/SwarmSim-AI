import asyncio
from rich.live import Live
from rich.table import Table
from backend.app.telemetry.telemetry_manager import TelemetryManager


def create_table(manager):
    table = Table(title="SwarmSim AI - Live Telemetry")

    table.add_column("Drone")
    table.add_column("Status")
    table.add_column("Battery")
    table.add_column("Altitude")
    table.add_column("Armed")
    table.add_column("In Air")
    table.add_column("Heartbeat Age")

    for agent in manager.agents.values():

        status = (
            "[green]ONLINE[/green]"
            if agent.connected
            else "[red]OFFLINE[/red]"
        )

        age = agent.heartbeat_age()

        table.add_row(
            f"D{agent.drone_id:02d}",
            status,
            f"{agent.battery:.1f}%",
            f"{agent.altitude:.2f} m",
            str(agent.armed),
            str(agent.in_air),
            f"{age:.2f} s"
        )

    return table


async def main():
    manager = TelemetryManager(10)

    task = asyncio.create_task(manager.start())

    try:
        with Live(
            create_table(manager),
            refresh_per_second=2
        ) as live:

            while True:
                if task.done():
                    await task

                live.update(create_table(manager))
                await asyncio.sleep(0.5)

    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
