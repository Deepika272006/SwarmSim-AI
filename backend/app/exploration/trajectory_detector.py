import math
import numpy as np
from itertools import combinations


class TrajectoryDetector:

    def __init__(self, speed=2.0, min_separation=5.0):

        if speed <= 0 or min_separation <= 0:
            raise ValueError("Invalid parameters")

        self.speed = speed
        self.min_separation = min_separation

    def build_trajectory(self, path, grid):

        if not path:
            raise ValueError("Empty path")

        points = np.asarray([
            [
                grid.origin_north
                + (r+0.5)*grid.resolution,

                grid.origin_east
                + (c+0.5)*grid.resolution
            ]
            for r, c in path
        ], dtype=float)

        distances = np.linalg.norm(
            np.diff(points, axis=0), axis=1
        )

        times = np.concatenate((
            [0.0],
            np.cumsum(distances/self.speed)
        ))

        return {
            "points": points,
            "times": times,
            "duration": float(times[-1])
        }

    def position_at(self, trajectory, time):

        points = trajectory["points"]
        times = trajectory["times"]

        return np.array([
            np.interp(time, times, points[:, 0]),
            np.interp(time, times, points[:, 1])
        ])

    def compare(self, first, second):

        times = sorted(set(
            first["times"].tolist()
            + second["times"].tolist()
        ))

        minimum = float("inf")
        closest_time = 0.0

        for t in times:

            distance = float(np.linalg.norm(
                self.position_at(first, t)
                - self.position_at(second, t)
            ))

            if distance < minimum:
                minimum = distance
                closest_time = t

        for start, end in zip(times, times[1:]):

            duration = end-start

            if duration <= 0:
                continue

            r0 = (
                self.position_at(first, start)
                - self.position_at(second, start)
            )

            r1 = (
                self.position_at(first, end)
                - self.position_at(second, end)
            )

            change = r1-r0

            denominator = float(
                np.dot(change, change)
            )

            if denominator == 0.0:
                fraction = 0.0
            else:
                fraction = float(np.clip(
                    -np.dot(r0, change)
                    / denominator,
                    0.0,
                    1.0
                ))

            offset = fraction*duration

            distance = float(np.linalg.norm(
                r0 + fraction*change
            ))

            if distance < minimum:
                minimum = distance
                closest_time = start+offset

        return {
            "minimum_distance_m": minimum,
            "closest_time_s": closest_time,
            "conflict": (
                minimum < self.min_separation
            )
        }

    def detect(self, trajectories):

        results = []

        for first, second in combinations(
            sorted(trajectories), 2
        ):

            result = self.compare(
                trajectories[first],
                trajectories[second]
            )

            results.append({
                "drone_1": first,
                "drone_2": second,
                **result
            })

        return sorted(
            results,
            key=lambda r: r["minimum_distance_m"]
        )
