import asyncio
import json
import time
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.mapping.virtual_environment import VirtualEnvironment
from backend.app.mapping.virtual_lidar import VirtualLiDAR
from backend.app.mapping.sensor_fusion import SensorFusion


async def main():

    telemetry = TelemetryManager(10)

    origin = json.loads(
        Path("simulation/configs/mission_origin.json").read_text()
    )

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    grid = OccupancyGrid()
    environment = VirtualEnvironment()
    lidar = VirtualLiDAR(environment)
    fusion = SensorFusion(grid)

    task = asyncio.create_task(telemetry.start())

    positions = {}

    try:

        print("Waiting for live PX4 telemetry...")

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
                raise RuntimeError("Telemetry timeout")

            await asyncio.sleep(0.5)

        print("ALL TEN DRONES CONNECTED")

        print("\nLIVE DRONE COORDINATES")

        for drone_id, agent in sorted(
            telemetry.agents.items()
        ):

            north, east = converter.global_to_local(
                agent.latitude,
                agent.longitude
            )

            positions[drone_id] = (north, east)

            print(
                f"D{drone_id:02d}: "
                f"North={north:.2f} m | "
                f"East={east:.2f} m"
            )

        print("\nCOLLABORATIVE MAPPING")

        for drone_id, position in positions.items():

            north, east = position

            measurements = lidar.scan(north, east)

            result = fusion.integrate_scan(
                drone_id,
                1,
                north,
                east,
                measurements
            )

            print(
                f"D{drone_id:02d}: "
                f"{result['updated_cells']} cells updated"
            )

        statistics = grid.get_statistics()

        assert statistics["contributing_drones"] == 10

        probabilities = grid.get_probability_map()

        classified = np.zeros_like(probabilities)

        classified[probabilities <= 0.3] = 1
        classified[probabilities >= 0.7] = 2

        colors = ListedColormap([
            "#64748b",
            "#22c55e",
            "#ef4444"
        ])

        fig, ax = plt.subplots(figsize=(12, 10))

        ax.imshow(
            classified,
            origin="lower",
            extent=[
                grid.origin_east,
                grid.origin_east + grid.width,
                grid.origin_north,
                grid.origin_north + grid.height
            ],
            cmap=colors,
            vmin=0,
            vmax=2,
            interpolation="nearest"
        )

        for drone_id, position in positions.items():

            north, east = position

            ax.scatter(
                east,
                north,
                color="#2563eb",
                edgecolors="white",
                marker="^",
                s=60
            )

            ax.text(
                east + 0.5,
                north + 0.5,
                f"D{drone_id:02d}",
                fontsize=8,
                color="white"
            )

        ax.set_title(
            "SwarmSim AI - Live PX4 Collaborative Mapping\n"
            f"Coverage: {statistics['coverage_percent']:.2f}%"
        )

        ax.set_xlabel("East (meters)")
        ax.set_ylabel("North (meters)")
        ax.set_aspect("equal")

        ax.legend(
            handles=[
                Patch(color="#64748b", label="Uncertain"),
                Patch(color="#22c55e", label="Free"),
                Patch(color="#ef4444", label="Occupied"),
                Patch(color="#2563eb", label="Drone")
            ],
            loc="upper right"
        )

        ax.grid(alpha=0.15)

        Path("data").mkdir(exist_ok=True)

        plt.tight_layout()

        plt.savefig(
            "data/live_occupancy_map.png",
            dpi=200
        )

        plt.close(fig)

        np.save(
            "data/live_occupancy_probabilities.npy",
            probabilities
        )

        report = {
            "position_source": "PX4 live telemetry",
            "sensor_source": "Python virtual LiDAR",
            "positions": positions,
            "statistics": statistics
        }

        Path("data/live_map_statistics.json").write_text(
            json.dumps(report, indent=2)
        )

        print("\nLIVE MAP STATISTICS")

        for key, value in statistics.items():
            print(f"{key}: {value}")

        print("\nLIVE COLLABORATIVE MAPPING COMPLETED")

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
