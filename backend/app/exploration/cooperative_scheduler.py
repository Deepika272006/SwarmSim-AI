import numpy as np

from backend.app.exploration.trajectory_scheduler import TrajectoryScheduler


class CooperativeScheduler(TrajectoryScheduler):

    def schedule(self, trajectories):

        baseline = super().schedule(trajectories)

        delays = baseline["delays"].copy()

        current = self.evaluate(
            trajectories, delays
        )

        joint_iterations = 0

        values = np.arange(
            0,
            self.max_delay + 1e-9,
            self.delay_step
        )

        while current["conflicts"]:

            best = None
            best_key = None

            current_count = len(
                current["conflicts"]
            )

            for conflict in current["conflicts"]:

                d1 = conflict["drone_1"]
                d2 = conflict["drone_2"]

                values1 = (
                    values
                    if trajectories[d1]["duration"] > 0
                    else [0.0]
                )

                values2 = (
                    values
                    if trajectories[d2]["duration"] > 0
                    else [0.0]
                )

                for delay1 in values1:

                    first = self.apply_delay(
                        trajectories[d1],
                        float(delay1)
                    )

                    for delay2 in values2:

                        second = self.apply_delay(
                            trajectories[d2],
                            float(delay2)
                        )

                        pair = self.detector.compare(
                            first, second
                        )

                        if pair["conflict"]:
                            continue

                        candidate = delays.copy()

                        candidate[d1] = float(delay1)
                        candidate[d2] = float(delay2)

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
                            ]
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

            joint_iterations += 1

        return {
            "status": (
                "SCHEDULE_APPROVED"
                if not current["conflicts"]
                else "SPATIAL_REROUTING_REQUIRED"
            ),
            "delays": delays,
            "initial_conflicts": baseline[
                "initial_conflicts"
            ],
            "greedy_remaining_conflicts": baseline[
                "remaining_conflicts"
            ],
            "remaining_conflicts": len(
                current["conflicts"]
            ),
            "minimum_separation_m": current[
                "minimum_separation_m"
            ],
            "joint_iterations": joint_iterations,
            "conflicts": current["conflicts"],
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
