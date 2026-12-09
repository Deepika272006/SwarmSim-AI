import asyncio
import json
import time
from pathlib import Path

import numpy as np

from backend.app.telemetry.telemetry_manager import TelemetryManager
from backend.app.mission.coordinate_converter import CoordinateConverter
from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.mapping.virtual_environment import VirtualEnvironment
from backend.app.mapping.virtual_lidar import VirtualLiDAR
from backend.app.mapping.sensor_fusion import SensorFusion
from backend.app.mapping.continuous_mapper import ContinuousMapper


async def main():

    telemetry = TelemetryManager(10)

    origin = json.loads(
        Path(
            "simulation/configs/mission_origin.json"
        ).read_text()
    )

    converter = CoordinateConverter(
        origin["latitude"],
        origin["longitude"]
    )

    grid = OccupancyGrid()
    environment = VirtualEnvironment()
    lidar = VirtualLiDAR(environment)
    fusion = SensorFusion(grid)

    mapper = ContinuousMapper(
        grid, lidar, fusion, converter
    )

    task = asyncio.create_task(telemetry.start())

    history = []

    try:

        print("Waiting for ten drones...")

        deadline = time.monotonic() + 180

        while True:

            if task.done():
                await task

            if all(
                agent.connected
                and agent.last_heartbeat > 0
                and agent.heartbeat_age() <= 2
                for agent in telemetry.agents.values()
            ):
                break

            if time.monotonic() > deadline:
                raise RuntimeError("Telemetry timeout")

            await asyncio.sleep(0.5)

        print("ALL TEN DRONES CONNECTED")
        print("FLIGHT COMMANDS DISABLED")
        print("Starting continuous mapping...\n")

        for cycle in range(1, 31):

            if task.done():
                await task

            result = mapper.update(
                telemetry.agents
            )

            statistics = grid.get_statistics()

            history.append({
                "cycle": cycle,
                "timestamp": time.time(),
                "coverage": statistics[
                    "coverage_percent"
                ],
                **result
            })

            print(
                f"Cycle {cycle:02d}/30 | "
                f"New scans: {result['integrated']} | "
                f"Stationary: {result['stationary']} | "
                f"Unavailable: {result['unavailable']} | "
                f"Coverage: "
                f"{statistics['coverage_percent']:.2f}%"
            )

            await asyncio.sleep(2)

        statistics = grid.get_statistics()

        print("\nCONTINUOUS MAPPING SUMMARY")

        for key, value in statistics.items():
            print(f"{key}: {value}")

        print("Total scans:", mapper.total_scans)
        print("Scans per drone:", mapper.scan_counts)

        assert statistics["contributing_drones"] == 10

        Path("data").mkdir(exist_ok=True)

        np.save(
            "data/continuous_occupancy_map.npy",
            grid.get_probability_map()
        )

        report = {
            "total_scans": mapper.total_scans,
            "scan_counts": mapper.scan_counts,
            "statistics": statistics,
            "history": history
        }

        Path(
            "data/continuous_mapping_report.json"
        ).write_text(
            json.dumps(report, indent=2)
        )

        print("\nCONTINUOUS MAPPING TEST COMPLETED")

    finally:

        task.cancel()

        await asyncio.gather(
            task, return_exceptions=True
        )


if __name__ == "__main__":
    asyncio.run(main())
