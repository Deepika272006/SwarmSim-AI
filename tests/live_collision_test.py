import asyncio
import json
import math

from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.console import Group

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.swarm.collision_predictor import CollisionPredictor


def create_dashboard(manager, converter, predictor):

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

        position = {
            "north": north,
            "east": east,
            "altitude": agent.absolute_altitude,
            "vn": agent.velocity_north,
            "ve": agent.velocity_east,
            "vd": agent.velocity_down
        }

        if not all(math.isfinite(v) for v in position.values()):
            continue

        positions[drone_id] = position

    results = predictor.predict(positions)

    table = Table(
        title="SwarmSim AI - Predictive Collision Monitor"
    )

    table.add_column("Drone Pair")
    table.add_column("Current")
    table.add_column("Predicted")
    table.add_column("CPA Time")
    table.add_column("Risk")

    safe = 0
    warning = 0
    critical = 0

    for result in results:

        risk = result["risk"]

        if risk == "SAFE":
            safe += 1

        elif risk == "WARNING":
            warning += 1

        else:
            critical += 1

    for result in results[:10]:

        risk = result["risk"]

        colors = {
            "SAFE": "green",
            "WARNING": "yellow",
            "CRITICAL": "red"
        }

        color = colors[risk]

        table.add_row(
            f"D{result['drone_1']:02d} - "
            f"D{result['drone_2']:02d}",

            f"{result['current_distance']:.2f} m",

            f"{result['predicted_distance']:.2f} m",

            f"{result['time_to_closest_approach']:.2f} s",

            f"[{color}]{risk}[/{color}]"
        )

    airborne = sum(
        agent.in_air
        for agent in manager.agents.values()
        if agent.drone_id in positions
    )

    summary = (
        f"Monitored drones: {len(positions)}/10\n"
        f"Unavailable drones: {10-len(positions)}\n"
        f"Airborne drones: {airborne}\n"
        f"Monitored pairs: {len(results)}/45\n"
        f"Prediction horizon: 10 seconds\n"
        f"Safe pairs: {safe}\n"
        f"Warning pairs: {warning}\n"
        f"Critical pairs: {critical}\n"
        f"Displaying 10 closest predicted pairs"
    )

    return Group(
        table,
        Panel(summary, title="Predictive Swarm Safety")
    )


async def main():

    with open("simulation/configs/mission_origin.json") as file:
        origin = json.load(file)

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    manager = TelemetryManager(10)

    predictor = CollisionPredictor()

    task = asyncio.create_task(manager.start())

    try:

        with Live(
            create_dashboard(manager, converter, predictor),
            refresh_per_second=2
        ) as live:

            while True:

                if task.done():
                    await task

                live.update(
                    create_dashboard(
                        manager,
                        converter,
                        predictor
                    )
                )

                await asyncio.sleep(0.5)

    finally:

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        print("\nCollision prediction monitor stopped")


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        pass
