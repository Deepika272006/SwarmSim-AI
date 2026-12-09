import numpy as np

from backend.app.exploration.astar_planner import AStarPlanner
from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler


class SpatialRerouter:

    def __init__(self):

        self.planner = AStarPlanner()
        self.scheduler = TrajectoryScheduler()
        self.detector = self.scheduler.detector

    def path_distance(self, path, grid):

        points = np.asarray(path, dtype=float)

        return float(
            np.linalg.norm(
                np.diff(points, axis=0),
                axis=1
            ).sum()*grid.resolution
        )

    def alternatives(self, path, safe, grid):

        start = tuple(path[0])
        goal = tuple(path[-1])

        probabilities = np.where(
            safe, 0.2, 1.0
        )

        seen = {tuple(map(tuple, path))}

        rows, cols = safe.shape

        for radius in [2, 4, 6, 8]:

            for dr, dc in [
                (-radius, 0),
                (radius, 0),
                (0, -radius),
                (0, radius),
                (-radius, -radius),
                (-radius, radius),
                (radius, -radius),
                (radius, radius)
            ]:

                via = (
                    start[0]+dr,
                    start[1]+dc
                )

                r, c = via

                if not (
                    0 <= r < rows
                    and 0 <= c < cols
                ):
                    continue

                if not safe[r, c]:
                    continue

                first = self.planner.plan(
                    probabilities,
                    grid,
                    start,
                    via
                )

                second = self.planner.plan(
                    probabilities,
                    grid,
                    via,
                    goal
                )

                if (
                    first["status"] != "PATH_FOUND"
                    or second["status"] != "PATH_FOUND"
                ):
                    continue

                candidate = (
                    first["path"]
                    + second["path"][1:]
                )

                key = tuple(map(tuple, candidate))

                if key in seen:
                    continue

                seen.add(key)

                if len(set(key)) != len(key):
                    continue

                yield candidate

    def resolve(self, paths, delays, safe, grid):

        paths = {
            d: list(map(tuple, path))
            for d, path in paths.items()
        }

        trajectories = {
            d: self.detector.build_trajectory(
                path, grid
            )
            for d, path in paths.items()
        }

        current = self.scheduler.evaluate(
            trajectories, delays
        )

        initial_conflicts = len(
            current["conflicts"]
        )

        events = []
        evaluated = 0

        while current["conflicts"]:

            involved = sorted({
                d
                for conflict in current["conflicts"]
                for d in [
                    conflict["drone_1"],
                    conflict["drone_2"]
                ]
                if len(paths[d]) > 1
            })

            best = None
            best_key = None

            for d in involved:

                for candidate in self.alternatives(
                    paths[d], safe, grid
                ):

                    trial = trajectories.copy()

                    trial[d] = (
                        self.detector.build_trajectory(
                            candidate, grid
                        )
                    )

                    evaluation = (
                        self.scheduler.evaluate(
                            trial, delays
                        )
                    )

                    evaluated += 1

                    count = len(
                        evaluation["conflicts"]
                    )

                    if count >= len(
                        current["conflicts"]
                    ):
                        continue

                    distance = self.path_distance(
                        candidate, grid
                    )

                    extra = distance-self.path_distance(
                        paths[d], grid
                    )

                    key = (
                        count,
                        extra,
                        -evaluation[
                            "minimum_separation_m"
                        ]
                    )

                    if best_key is None or key < best_key:

                        best_key = key

                        best = (
                            d,
                            candidate,
                            trial,
                            evaluation
                        )

            if best is None:
                break

            d, candidate, trial, evaluation = best

            events.append({
                "drone_id": d,
                "old_distance_m": self.path_distance(
                    paths[d], grid
                ),
                "new_distance_m": self.path_distance(
                    candidate, grid
                ),
                "conflicts_before": len(
                    current["conflicts"]
                ),
                "conflicts_after": len(
                    evaluation["conflicts"]
                )
            })

            paths[d] = candidate
            trajectories = trial
            current = evaluation

        return {
            "status": (
                "REROUTING_APPROVED"
                if not current["conflicts"]
                else "UNRESOLVED_CONFLICTS"
            ),
            "paths": paths,
            "delays": delays,
            "initial_conflicts": initial_conflicts,
            "remaining_conflicts": len(
                current["conflicts"]
            ),
            "minimum_separation_m": current[
                "minimum_separation_m"
            ],
            "evaluated_alternatives": evaluated,
            "rerouting_events": events,
            "pair_results": current["results"]
        }
