import asyncio
import json

from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.console import Group

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.swarm.separation_monitor import SeparationMonitor


def create_dashboard(manager, converter, monitor):

    positions = {}

    for drone_id, agent in manager.agents.items():

        if not agent.connected:
            continue

        if agent.last_heartbeat == 0:
            continue

        if agent.heartbeat_age() > 5.0:
            continue

        north, east = converter.global_to_local(
            agent.latitude,
            agent.longitude
        )

        positions[drone_id] = {
            "north": north,
            "east": east,
            "altitude": agent.absolute_altitude
        }

    results = monitor.evaluate(positions)

    table = Table(
        title="SwarmSim AI - Live Separation Monitor"
    )

    table.add_column("Drone Pair")
    table.add_column("Distance")
    table.add_column("Status")

    safe = 0
    warning = 0
    critical = 0

    for result in results:

        status = result["status"]

        if status == "SAFE":
            safe += 1
            color = "green"

        elif status == "WARNING":
            warning += 1
            color = "yellow"

        else:
            critical += 1
            color = "red"

        table.add_row(
            f"D{result['drone_1']:02d} - "
            f"D{result['drone_2']:02d}",
            f"{result['distance']:.2f} m",
            f"[{color}]{status}[/{color}]"
        )

    minimum = (
        f"{results[0]['distance']:.2f} m"
        if results else "Unavailable"
    )

    historical = (
        f"{monitor.minimum_distance:.2f} m"
        if monitor.minimum_distance != float("inf")
        else "Unavailable"
    )

    summary = (
        f"Monitored drones: {len(positions)}/10\n"
        f"Unavailable drones: {10-len(positions)}\n"
        f"Monitored pairs: {len(results)}/45\n"
        f"Safe pairs: {safe}\n"
        f"Warning pairs: {warning}\n"
        f"Critical pairs: {critical}\n"
        f"Current minimum separation: {minimum}\n"
        f"Historical minimum separation: {historical}"
    )

    return Group(
        table,
        Panel(summary, title="Swarm Separation Status")
    )


async def main():

    with open("simulation/configs/mission_origin.json") as file:
        origin = json.load(file)

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = TelemetryManager(10)
    monitor = SeparationMonitor()

    task = asyncio.create_task(manager.start())

    try:

        with Live(
            create_dashboard(manager, converter, monitor),
            refresh_per_second=2
        ) as live:

            while True:

                if task.done():
                    await task

                live.update(
                    create_dashboard(
                        manager,
                        converter,
                        monitor
                    )
                )

                await asyncio.sleep(0.5)

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        print("\nSeparation monitoring stopped")


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        pass
