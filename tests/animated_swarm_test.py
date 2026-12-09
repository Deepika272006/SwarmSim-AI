import json
import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.colors import ListedColormap
from pathlib import Path

from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler


grid = OccupancyGrid()
scheduler = TrajectoryScheduler()
detector = scheduler.detector

report = json.loads(
    Path("data/adaptive_formation_report.json").read_text()
)

formation = next(
    r for r in report["results"]
    if r["formation_spacing_m"] == 9
)

assert formation["schedule"]["status"] == "SCHEDULE_APPROVED"

safe = np.load("data/clearance_safe_map.npy")

probabilities = np.load(
    "data/continuous_occupancy_map.npy"
)

paths = {
    a["drone_id"]: a["path"]
    for a in formation["allocation"]["assignments"]
}

active = set(paths)

for p in formation["formation"]["positions"]:

    d = p["drone_id"]

    if d not in paths:
        paths[d] = [(p["row"], p["col"])]

delays = {
    int(d): t
    for d, t in formation["schedule"]["delays"].items()
}

trajectories = {
    d: scheduler.apply_delay(
        detector.build_trajectory(path, grid),
        delays[d]
    )
    for d, path in paths.items()
}

pairs = detector.detect(trajectories)

assert len(pairs) == 45
assert not any(p["conflict"] for p in pairs)

duration = max(
    t["duration"] for t in trajectories.values()
)

print("="*60)
print("SWARMSIM AI - ANIMATED MISSION VISUALIZATION")
print("="*60)

print("Formation spacing: 9 m")
print("Drone count:", len(trajectories))
print("Active drones:", len(active))
print("Standby drones:", 10-len(active))
print("Mission duration:", round(duration, 2), "s")

print(
    "Minimum predicted separation:",
    round(min(p["minimum_distance_m"] for p in pairs), 3)
)

fig, ax = plt.subplots(figsize=(10, 8))

fig.patch.set_facecolor("#0f172a")
ax.set_facecolor("#0f172a")

background = np.zeros_like(probabilities)
background[probabilities <= 0.3] = 1
background[safe] = 2
background[probabilities >= 0.7] = 3

extent = [
    grid.origin_east,
    grid.origin_east + safe.shape[1]*grid.resolution,
    grid.origin_north,
    grid.origin_north + safe.shape[0]*grid.resolution
]

ax.imshow(
    background,
    origin="lower",
    extent=extent,
    cmap=ListedColormap([
        "#1e293b",
        "#475569",
        "#164e63",
        "#991b1b"
    ]),
    vmin=0,
    vmax=3
)

colors = plt.get_cmap("tab10")

markers = {}
labels = {}
trails = {}

all_points = []

for d, trajectory in trajectories.items():

    points = trajectory["points"]

    all_points.extend(points.tolist())

    color = colors(d-1)

    ax.plot(
        points[:, 1],
        points[:, 0],
        linestyle="--",
        color=color,
        alpha=0.35
    )

    if d in active:

        ax.scatter(
            points[-1, 1],
            points[-1, 0],
            marker="*",
            s=150,
            color=color
        )

    marker, = ax.plot(
        [], [],
        marker="^" if d in active else "s",
        markersize=9,
        color=color,
        linestyle="None"
    )

    trail, = ax.plot(
        [], [],
        color=color,
        linewidth=2
    )

    markers[d] = marker
    trails[d] = trail

    labels[d] = ax.text(
        0, 0, f"D{d:02d}",
        color="white",
        fontsize=8
    )

points = np.array(all_points)

ax.set_xlim(
    points[:, 1].min()-5,
    points[:, 1].max()+5
)

ax.set_ylim(
    points[:, 0].min()-5,
    points[:, 0].max()+5
)

ax.set_aspect("equal")
ax.set_xlabel("East (m)", color="white")
ax.set_ylabel("North (m)", color="white")
ax.tick_params(colors="white")
ax.grid(alpha=0.12)

ax.set_title(
    "SWARMSIM AI | Adaptive Swarm Exploration",
    color="white",
    fontsize=15
)

status = ax.text(
    0.02, 0.98, "",
    transform=ax.transAxes,
    va="top",
    color="white",
    fontsize=10,
    bbox=dict(
        facecolor="#0f172a",
        alpha=0.9
    )
)

frames = np.linspace(
    0, duration+2,
    int((duration+2)*5)+1
)


def update(t):

    positions = {}

    for d, trajectory in trajectories.items():

        n, e = detector.position_at(
            trajectory, t
        )

        positions[d] = np.array([n, e])

        markers[d].set_data([e], [n])

        labels[d].set_position(
            (e+0.4, n+0.4)
        )

        past = trajectory["points"][
            trajectory["times"] <= t
        ]

        past = np.vstack(
            [past, [n, e]]
        )

        trails[d].set_data(
            past[:, 1], past[:, 0]
        )

    ids = sorted(positions)

    minimum = min(
        np.linalg.norm(
            positions[a]-positions[b]
        )
        for i, a in enumerate(ids)
        for b in ids[i+1:]
    )

    completed = sum(
        t >= trajectories[d]["duration"]
        for d in active
    )

    status.set_text(
        f"Time: {t:.1f} s\n"
        f"Separation: {minimum:.2f} m\n"
        f"Targets reached: {completed}/9\n"
        f"Standby: 1\n"
        f"Status: {'SAFE' if minimum >= 5-1e-9 else 'CONFLICT'}"
    )

    status.set_color(
        "#4ade80" if minimum >= 5-1e-9
        else "#f87171"
    )

    return [
        *markers.values(),
        *trails.values(),
        *labels.values(),
        status
    ]


animation = FuncAnimation(
    fig,
    update,
    frames=frames,
    interval=200,
    blit=False
)

print("\nGenerating animation...")

animation.save(
    "data/adaptive_swarm_mission.gif",
    writer=PillowWriter(fps=5),
    dpi=85
)

update(duration+2)

fig.savefig(
    "data/adaptive_swarm_final.png",
    dpi=150,
    facecolor=fig.get_facecolor()
)

plt.close(fig)

print("\nFILES GENERATED")
print("data/adaptive_swarm_mission.gif")
print("data/adaptive_swarm_final.png")

print("\nVISUALIZATION COMPLETED")
