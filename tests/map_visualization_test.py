import json
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch, Circle

from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.mapping.virtual_environment import VirtualEnvironment
from backend.app.mapping.virtual_lidar import VirtualLiDAR
from backend.app.mapping.sensor_fusion import SensorFusion


def main():

    grid = OccupancyGrid()
    environment = VirtualEnvironment()
    lidar = VirtualLiDAR(environment)
    fusion = SensorFusion(grid)

    positions = [
        (25, 20),
        (25, 40),
        (25, 60),
        (25, 80),
        (25, 100),
        (55, 10),
        (55, 30),
        (55, 60),
        (55, 80),
        (55, 100)
    ]

    print("Generating collaborative occupancy map...")

    for drone_id, position in enumerate(
        positions, start=1
    ):

        north, east = position

        measurements = lidar.scan(north, east)

        result = fusion.integrate_scan(
            drone_id, 1, north, east, measurements
        )

        print(
            f"D{drone_id:02d}: "
            f"{result['updated_cells']} cells updated"
        )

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

    extent = [
        grid.origin_east,
        grid.origin_east + grid.width,
        grid.origin_north,
        grid.origin_north + grid.height
    ]

    ax.imshow(
        classified,
        origin="lower",
        extent=extent,
        cmap=colors,
        vmin=0,
        vmax=2,
        interpolation="nearest"
    )

    for drone_id, position in enumerate(
        positions, start=1
    ):

        north, east = position

        circle = Circle(
            (east, north),
            lidar.max_range,
            fill=False,
            color="#38bdf8",
            linestyle="--",
            linewidth=0.7,
            alpha=0.5
        )

        ax.add_patch(circle)

        ax.scatter(
            east,
            north,
            color="#2563eb",
            edgecolors="white",
            marker="^",
            s=100,
            zorder=5
        )

        ax.text(
            east + 2,
            north + 2,
            f"D{drone_id:02d}",
            color="white",
            fontsize=9,
            fontweight="bold"
        )

    statistics = grid.get_statistics()

    ax.set_title(
        "SwarmSim AI - Collective Intelligence\n"
        f"Coverage: {statistics['coverage_percent']:.2f}%"
        " | Drones: 10",
        fontsize=16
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
        "data/shared_occupancy_map.png",
        dpi=200,
        bbox_inches="tight"
    )

    plt.close(fig)

    np.save(
        "data/occupancy_probabilities.npy",
        probabilities
    )

    with open("data/map_statistics.json", "w") as file:
        json.dump(statistics, file, indent=2)

    print("\nMAP STATISTICS")

    for key, value in statistics.items():
        print(f"{key}: {value}")

    print("\nGENERATED FILES")
    print("data/shared_occupancy_map.png")
    print("data/occupancy_probabilities.npy")
    print("data/map_statistics.json")

    print("\nSHARED MAP VISUALIZATION COMPLETED")


if __name__ == "__main__":
    main()
