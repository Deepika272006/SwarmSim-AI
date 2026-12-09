import heapq
import math
import numpy as np

from backend.app.exploration.trajectory_detector import TrajectoryDetector


class SpaceTimeAStar:

    def __init__(self, min_separation=5.0,
                 dt=0.75, max_time=60.0):

        self.detector = TrajectoryDetector(
            min_separation=min_separation
        )

        self.dt = dt
        self.max_steps = int(max_time / dt)
        self.min_separation = min_separation

    def center(self, cell, grid):

        r, c = cell

        return np.array([
            grid.origin_north
            + (r+0.5)*grid.resolution,

            grid.origin_east
            + (c+0.5)*grid.resolution
        ])

    def safe_transition(self, a, b, t0, t1,
                        reservations):

        for other in reservations.values():

            times = [t0, t1]

            times.extend(
                float(t)
                for t in other["times"]
                if t0 < t < t1
            )

            times = sorted(set(times))

            for start, end in zip(
                times, times[1:]
            ):

                p0 = a + (b-a)*(
                    (start-t0)/(t1-t0)
                )

                p1 = a + (b-a)*(
                    (end-t0)/(t1-t0)
                )

                q0 = self.detector.position_at(
                    other, start
                )

                q1 = self.detector.position_at(
                    other, end
                )

                r0 = p0-q0
                delta = (p1-q1)-r0

                denominator = float(
                    np.dot(delta, delta)
                )

                fraction = 0.0

                if denominator > 1e-12:

                    fraction = float(np.clip(
                        -np.dot(r0, delta)
                        / denominator,
                        0, 1
                    ))

                distance = np.linalg.norm(
                    r0 + fraction*delta
                )

                if distance < (
                    self.min_separation-1e-9
                ):
                    return False

        return True

    def plan(self, start, goal, safe,
             grid, reservations):

        start = tuple(start)
        goal = tuple(goal)

        rows, cols = safe.shape

        def allowed(r, c):

            return (
                0 <= r < rows
                and 0 <= c < cols
                and safe[r, c]
            )

        if not allowed(*start) or not allowed(*goal):

            return {
                "status": "INVALID_ENDPOINT"
            }

        def heuristic(r, c):

            return max(
                abs(r-goal[0]),
                abs(c-goal[1])
            )

        initial = (*start, 0)

        queue = [
            (heuristic(*start), initial)
        ]

        parents = {initial: None}

        moves = [
            (0, 0),
            (-1, 0), (1, 0),
            (0, -1), (0, 1),
            (-1, -1), (-1, 1),
            (1, -1), (1, 1)
        ]

        expanded = 0

        while queue:

            _, state = heapq.heappop(queue)

            r, c, step = state

            expanded += 1

            position = self.center(
                (r, c), grid
            )

            if (r, c) == goal:

                end_time = max(
                    [step*self.dt+self.dt]
                    + [
                        t["duration"]
                        for t in reservations.values()
                    ]
                )

                if self.safe_transition(
                    position,
                    position,
                    step*self.dt,
                    end_time,
                    reservations
                ):

                    states = []
                    node = state

                    while node is not None:

                        states.append(node)
                        node = parents[node]

                    states.reverse()

                    path = [
                        (r, c)
                        for r, c, _ in states
                    ]

                    points = np.array([
                        self.center(cell, grid)
                        for cell in path
                    ])

                    times = np.array([
                        s*self.dt
                        for _, _, s in states
                    ])

                    return {
                        "status": "PATH_FOUND",
                        "path": path,
                        "trajectory": {
                            "points": points,
                            "times": times,
                            "duration": float(
                                times[-1]
                            )
                        },
                        "waiting_steps": sum(
                            a == b
                            for a, b in zip(
                                path, path[1:]
                            )
                        ),
                        "expanded_states": expanded
                    }

            if step >= self.max_steps:
                continue

            for dr, dc in moves:

                nr = r+dr
                nc = c+dc

                if not allowed(nr, nc):
                    continue

                if dr and dc:

                    if not (
                        allowed(r+dr, c)
                        and allowed(r, c+dc)
                    ):
                        continue

                next_state = (
                    nr, nc, step+1
                )

                if next_state in parents:
                    continue

                destination = self.center(
                    (nr, nc), grid
                )

                if not self.safe_transition(
                    position,
                    destination,
                    step*self.dt,
                    (step+1)*self.dt,
                    reservations
                ):
                    continue

                parents[next_state] = state

                priority = (
                    step+1+heuristic(nr, nc)
                )

                heapq.heappush(
                    queue,
                    (priority, next_state)
                )

        return {
            "status": "NO_SAFE_PATH",
            "expanded_states": expanded
        }
