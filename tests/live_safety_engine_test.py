import asyncio
import json
import time

from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.console import Group

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.swarm.safety_engine import SafetyEngine


def create_dashboard(manager, converter, engine, reference):

    positions = {}
    ages = {}

    table = Table(title="SwarmSim AI - Autonomous Safety Engine")

    table.add_column("Drone")
    table.add_column("Position Age")
    table.add_column("Velocity Age")
    table.add_column("Flight State")
    table.add_column("Telemetry")

    ready = 0

    for drone_id, agent in manager.agents.items():

        position_age = agent.heartbeat_age()

        velocity_age = (
            time.monotonic() - agent.last_velocity_update
            if agent.last_velocity_update > 0
            else float("inf")
        )

        age = max(position_age, velocity_age)

        valid = agent.connected and age <= 2.0

        if valid:
            ready += 1

        table.add_row(
            f"D{drone_id:02d}",
            f"{position_age:.2f} s",
            f"{velocity_age:.2f} s",
            "AIRBORNE" if agent.in_air else "GROUND",
            "[green]READY[/green]" if valid
            else "[red]UNAVAILABLE[/red]"
        )

        if not valid:
            continue

        north, east = converter.global_to_local(
            agent.latitude,
            agent.longitude
        )

        positions[drone_id] = {
            "north": north,
            "east": east,
            "altitude": agent.absolute_altitude - reference,
            "vn": agent.velocity_north,
            "ve": agent.velocity_east,
            "vd": agent.velocity_down
        }

        ages[drone_id] = age

    airborne = sum(
        agent.in_air
        for agent in manager.agents.values()
    )

    if ready != 10:

        status = "WAITING FOR FRESH TELEMETRY"
        recommendations = []

    else:

        result = engine.evaluate(
            positions,
            manager.agents,
            ages
        )

        status = result["status"]
        recommendations = result["recommendations"]

    summary = (
        f"Telemetry ready: {ready}/10\n"
        f"Airborne drones: {airborne}\n"
        f"Safety engine: {status}\n"
        f"Recommendations: {len(recommendations)}\n"
        f"Common altitude reference: {reference:.3f} m\n"
        f"Flight commands: DISABLED\n"
        f"Operating mode: PASSIVE VALIDATION"
    )

    return Group(
        table,
        Panel(summary, title="Autonomous Safety Status")
    )


async def main():

    with open("simulation/configs/mission_origin.json") as file:
        origin = json.load(file)

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    with open("simulation/configs/altitude_reference.json") as file:
        reference = json.load(file)["reference_altitude_m"]

    manager = TelemetryManager(10)
    engine = SafetyEngine()

    task = asyncio.create_task(manager.start())

    try:

        with Live(
            create_dashboard(manager, converter, engine, reference),
            refresh_per_second=2
        ) as live:

            while True:

                if task.done():
                    await task

                live.update(
                    create_dashboard(
                        manager,
                        converter,
                        engine,
                        reference
                    )
                )

                await asyncio.sleep(0.5)

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        print("\nSafety monitor stopped")


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        pass
