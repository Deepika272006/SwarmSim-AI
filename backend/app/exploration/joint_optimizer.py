from backend.app.exploration.spatial_rerouter import SpatialRerouter


class JointOptimizer(SpatialRerouter):

    def resolve(self, paths, delays, safe, grid):

        paths = {
            d: list(map(tuple, path))
            for d, path in paths.items()
        }

        trajectories = {
            d: self.detector.build_trajectory(path, grid)
            for d, path in paths.items()
        }

        current = self.scheduler.evaluate(
            trajectories, delays
        )

        initial = len(current["conflicts"])
        evaluated = 0
        events = []

        while current["conflicts"]:

            best = None
            best_key = None

            involved = sorted({
                d
                for c in current["conflicts"]
                for d in [c["drone_1"], c["drone_2"]]
                if len(paths[d]) > 1
            })

            for d in involved:

                candidates = [paths[d]]

                candidates.extend(
                    self.alternatives(
                        paths[d], safe, grid
                    )
                )

                for path in candidates:

                    trajectory = (
                        self.detector.build_trajectory(
                            path, grid
                        )
                    )

                    trial = trajectories.copy()
                    trial[d] = trajectory

                    for step in range(61):

                        delay = step * 0.5

                        new_delays = delays.copy()
                        new_delays[d] = delay

                        delayed = self.scheduler.apply_delay(
                            trajectory, delay
                        )

                        evaluated += 1

                        pair_conflicts = 0

                        for other in trial:

                            if other == d:
                                continue

                            other_trajectory = (
                                self.scheduler.apply_delay(
                                    trial[other],
                                    new_delays[other]
                                )
                            )

                            check = self.detector.compare(
                                delayed,
                                other_trajectory
                            )

                            if check["conflict"]:
                                pair_conflicts += 1

                        old_pair_conflicts = sum(
                            d in [
                                c["drone_1"],
                                c["drone_2"]
                            ]
                            for c in current["conflicts"]
                        )

                        if pair_conflicts >= old_pair_conflicts:
                            continue

                        evaluation = self.scheduler.evaluate(
                            trial, new_delays
                        )

                        count = len(
                            evaluation["conflicts"]
                        )

                        if count >= len(current["conflicts"]):
                            continue

                        extra = (
                            self.path_distance(path, grid)
                            - self.path_distance(paths[d], grid)
                        )

                        key = (
                            count,
                            extra,
                            sum(new_delays.values()),
                            -evaluation["minimum_separation_m"]
                        )

                        if best_key is None or key < best_key:

                            best_key = key

                            best = (
                                d, path, trial,
                                new_delays, evaluation
                            )

            if best is None:
                break

            d, path, trial, new_delays, evaluation = best

            events.append({
                "drone_id": d,
                "old_distance_m": self.path_distance(
                    paths[d], grid
                ),
                "new_distance_m": self.path_distance(
                    path, grid
                ),
                "old_delay_s": delays[d],
                "new_delay_s": new_delays[d],
                "conflicts_before": len(
                    current["conflicts"]
                ),
                "conflicts_after": len(
                    evaluation["conflicts"]
                )
            })

            paths[d] = path
            trajectories = trial
            delays = new_delays
            current = evaluation

        return {
            "status": (
                "JOINT_PLAN_APPROVED"
                if not current["conflicts"]
                else "UNRESOLVED_CONFLICTS"
            ),
            "paths": paths,
            "delays": delays,
            "initial_conflicts": initial,
            "remaining_conflicts": len(
                current["conflicts"]
            ),
            "minimum_separation_m": current[
                "minimum_separation_m"
            ],
            "evaluated_candidates": evaluated,
            "events": events,
            "pair_results": current["results"]
        }
