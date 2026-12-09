import json
import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from pathlib import Path
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.exploration.astar_planner import AStarPlanner


def main():

    grid = OccupancyGrid()
    planner = AStarPlanner()

    probabilities = np.load(
        "data/continuous_occupancy_map.npy"
    )

    frontier = np.load(
        "data/frontier_map.npy"
    )

    routes = json.loads(
        Path("data/exploration_routes.json").read_text()
    )

    print("="*60)
    print("SWARMSIM AI - EXPLORATION VISUALIZATION")
    print("="*60)

    classified = np.ones(
        probabilities.shape,
        dtype=int
    )

    classified[probabilities <= 0.3] = 0
    classified[probabilities >= 0.7] = 2

    cmap = ListedColormap([
        "#bbf7d0",
        "#d1d5db",
        "#ef4444"
    ])

    rows, cols = probabilities.shape

    extent = [
        grid.origin_east,
        grid.origin_east + cols*grid.resolution,
        grid.origin_north,
        grid.origin_north + rows*grid.resolution
    ]

    fig, ax = plt.subplots(figsize=(14, 11))

    ax.imshow(
        classified,
        origin="lower",
        extent=extent,
        cmap=cmap,
        vmin=0,
        vmax=2,
        interpolation="nearest"
    )

    fr, fc = np.where(frontier)

    ax.scatter(
        grid.origin_east + (fc+0.5)*grid.resolution,
        grid.origin_north + (fr+0.5)*grid.resolution,
        color="#f59e0b",
        s=12,
        label="Frontier cells",
        zorder=3
    )

    allowed = planner.traversable_map(
        probabilities, grid
    )

    colors = plt.get_cmap("tab10")

    total_distance = 0
    valid_routes = 0
    route_cells = {}

    for route in routes:

        if route["status"] != "PATH_FOUND":
            continue

        drone_id = route["drone_id"]

        path = np.asarray(route["path"])

        assert all(
            allowed[r, c]
            for r, c in path
        )

        north = (
            grid.origin_north
            + (path[:, 0]+0.5)*grid.resolution
        )

        east = (
            grid.origin_east
            + (path[:, 1]+0.5)*grid.resolution
        )

        color = colors(drone_id-1)

        ax.plot(
            east,
            north,
            color=color,
            linewidth=2,
            label=f"D{drone_id:02d}",
            zorder=4
        )

        ax.scatter(
            east[0],
            north[0],
            marker="^",
            color=color,
            edgecolor="black",
            s=90,
            zorder=5
        )

        ax.scatter(
            east[-1],
            north[-1],
            marker="*",
            color=color,
            edgecolor="black",
            s=220,
            zorder=6
        )

        ax.annotate(
            f"D{drone_id:02d}",
            (east[-1], north[-1]),
            xytext=(5, 7),
            textcoords="offset points",
            fontsize=10,
            fontweight="bold"
        )

        for cell in set(map(tuple, path)):

            route_cells.setdefault(
                cell, set()
            ).add(drone_id)

        total_distance += route["distance_m"]
        valid_routes += 1

        print(
            f"D{drone_id:02d} | "
            f"Waypoints: {len(path)} | "
            f"Distance: {route['distance_m']:.2f} m"
        )

    shared = [
        cell for cell, drones in route_cells.items()
        if len(drones) > 1
    ]

    if shared:

        shared = np.asarray(shared)

        ax.scatter(
            grid.origin_east
            + (shared[:, 1]+0.5)*grid.resolution,
            grid.origin_north
            + (shared[:, 0]+0.5)*grid.resolution,
            marker="x",
            color="red",
            s=40,
            label="Shared route cells",
            zorder=7
        )

    ax.axvline(
        0,
        color="black",
        linestyle="--",
        linewidth=1.5
    )

    ax.axhline(
        -20,
        color="black",
        linestyle="--",
        linewidth=1.5
    )

    ax.set_xlim(-25, 40)
    ax.set_ylim(-30, 35)

    ax.set_xlabel("East (m)")
    ax.set_ylabel("North (m)")

    ax.set_title(
        "SwarmSim AI\n"
        "Uncertainty-Aware Autonomous Exploration",
        fontsize=18,
        fontweight="bold"
    )

    ax.set_aspect("equal")
    ax.grid(alpha=0.15)

    handles, labels = ax.get_legend_handles_labels()

    handles += [
        Patch(color="#bbf7d0", label="Known free"),
        Patch(color="#d1d5db", label="Unknown"),
        Patch(color="#ef4444", label="Occupied")
    ]

    ax.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(1.02, 1)
    )

    fig.text(
        0.5,
        0.02,
        f"Routes: {valid_routes}/10 | "
        f"Total distance: {total_distance:.2f} m | "
        f"Shared route cells: {len(shared)}",
        ha="center",
        fontsize=12
    )

    plt.tight_layout(rect=[0, 0.05, 1, 1])

    output = "data/autonomous_exploration_routes.png"

    plt.savefig(
        output,
        dpi=200,
        bbox_inches="tight"
    )

    plt.close(fig)

    print("\nValid routes:", valid_routes)
    print(f"Total distance: {total_distance:.2f} m")
    print("Shared route cells:", len(shared))

    print("\nSaved visualization:", output)

    print("\nEXPLORATION VISUALIZATION COMPLETED")


if __name__ == "__main__":
    main()
