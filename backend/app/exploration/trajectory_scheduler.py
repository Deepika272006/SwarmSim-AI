import math
import numpy as np

from backend.app.exploration.trajectory_detector import TrajectoryDetector


class TrajectoryScheduler:

    def __init__(
        self,
        speed=2.0,
        min_separation=5.0,
        delay_step=0.5,
        max_delay=30.0
    ):

        self.detector = TrajectoryDetector(
            speed=speed,
            min_separation=min_separation + 1e-6
        )

        self.delay_step = delay_step
        self.max_delay = max_delay

    def apply_delay(self, trajectory, delay):

        if delay < 0 or not math.isfinite(delay):
            raise ValueError("Invalid delay")

        points = trajectory["points"].copy()
        times = trajectory["times"].copy()

        if delay == 0:

            return {
                "points": points,
                "times": times,
                "duration": float(times[-1])
            }

        points = np.vstack((
            points[0],
            points
        ))

        times = np.concatenate((
            [0.0],
            times + delay
        ))

        return {
            "points": points,
            "times": times,
            "duration": float(times[-1])
        }

    def evaluate(self, trajectories, delays):

        scheduled = {
            drone_id: self.apply_delay(
                trajectory,
                delays[drone_id]
            )
            for drone_id, trajectory
            in trajectories.items()
        }

        results = self.detector.detect(scheduled)

        conflicts = [
            r for r in results
            if r["conflict"]
        ]

        minimum = min(
            (
                r["minimum_distance_m"]
                for r in results
            ),
            default=None
        )

        return {
            "scheduled": scheduled,
            "results": results,
            "conflicts": conflicts,
            "minimum_separation_m": minimum
        }

    def schedule(self, trajectories):

        delays = {
            drone_id: 0.0
            for drone_id in trajectories
        }

        initial = self.evaluate(
            trajectories, delays
        )

        current = initial

        iterations = 0

        steps = int(
            self.max_delay/self.delay_step
        )

        while current["conflicts"]:

            involved = sorted({
                drone_id
                for conflict in current["conflicts"]
                for drone_id in (
                    conflict["drone_1"],
                    conflict["drone_2"]
                )
                if trajectories[drone_id]["duration"] > 0
            })

            best = None
            best_key = None

            current_count = len(
                current["conflicts"]
            )

            for drone_id in involved:

                for step in range(steps+1):

                    delay = step*self.delay_step

                    if delay == delays[drone_id]:
                        continue

                    candidate = delays.copy()
                    candidate[drone_id] = delay

                    evaluation = self.evaluate(
                        trajectories,
                        candidate
                    )

                    count = len(
                        evaluation["conflicts"]
                    )

                    if count >= current_count:
                        continue

                    key = (
                        count,
                        sum(candidate.values()),
                        -evaluation[
                            "minimum_separation_m"
                        ],
                        drone_id
                    )

                    if best_key is None or key < best_key:

                        best_key = key

                        best = (
                            candidate,
                            evaluation
                        )

            if best is None:
                break

            delays, current = best

            iterations += 1

        return {
            "status": (
                "SCHEDULE_APPROVED"
                if not current["conflicts"]
                else "UNRESOLVED_CONFLICTS"
            ),
            "delays": delays,
            "initial_conflicts": len(
                initial["conflicts"]
            ),
            "remaining_conflicts": len(
                current["conflicts"]
            ),
            "minimum_separation_m": current[
                "minimum_separation_m"
            ],
            "iterations": iterations,
            "pair_results": current["results"],
            "mission_duration_s": max(
                (
                    t["duration"]
                    for t in current[
                        "scheduled"
                    ].values()
                ),
                default=0.0
            )
        }
