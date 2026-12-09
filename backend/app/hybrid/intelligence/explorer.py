import math

from backend.app.mapping.virtual_environment import VirtualEnvironment
from backend.app.mapping.virtual_lidar import VirtualLiDAR
from backend.app.mapping.occupancy_grid import OccupancyGrid
from backend.app.mapping.sensor_fusion import SensorFusion
from backend.app.exploration.information_gain import InformationGain


def point_segment_distance(p, a, b):

    dx = b[0] - a[0]
    dy = b[1] - a[1]

    length = dx*dx + dy*dy

    if length < 1e-12:
        return math.dist(p[:2], a[:2])

    u = (
        (p[0]-a[0])*dx +
        (p[1]-a[1])*dy
    ) / length

    u = max(0.0, min(1.0, u))

    return math.hypot(
        p[0]-a[0]-u*dx,
        p[1]-a[1]-u*dy
    )


class HybridExplorer:

    def __init__(self):

        self.environment = VirtualEnvironment()

        self.lidar = VirtualLiDAR(
            self.environment
        )

        self.grid = OccupancyGrid()

        self.fusion = SensorFusion(
            self.grid
        )

        self.gain = InformationGain()

        self.scan_id = 0
        self.assignments = []
        self.completed = []
        self.visited = set()

    def scan(self, states):

        for drone_id, state in states.items():

            if not state.armed or not state.in_air:
                continue

            east, north, altitude = state.pos

            if altitude < 5:
                continue

            measurements = self.lidar.scan(
                north, east
            )

            self.scan_id += 1

            self.fusion.integrate_scan(
                drone_id,
                self.scan_id,
                north,
                east,
                measurements
            )

        return self.grid.get_statistics()

    def route_clear(self, drone_id, start,
                    target, states, governor):

        if not governor.inside_fence(target):
            return False

        if abs(target[2]-start[2]) > 0.5:
            return False

        for other_id, other in states.items():

            if other_id == drone_id:
                continue

            if point_segment_distance(
                other.pos, start, target
            ) < 8.0:

                return False

        # Check the complete route against
        # the synthetic environment.

        distance = math.dist(start[:2], target[:2])

        steps = max(
            1, math.ceil(distance / 0.25)
        )

        for k in range(steps+1):

            u = k / steps

            east = start[0] + u*(target[0]-start[0])
            north = start[1] + u*(target[1]-start[1])

            for obstacle in self.environment.obstacles:

                if (
                    obstacle["north_min"]-2 <= north
                    <= obstacle["north_max"]+2
                    and
                    obstacle["east_min"]-2 <= east
                    <= obstacle["east_max"]+2
                ):

                    return False

        return True

    def select(self, states, governor, eligible):

        candidates = []

        for drone_id in sorted(eligible):

            state = states[drone_id]

            if not state.armed or not state.in_air:
                continue

            if state.battery < 30:
                continue

            east, north, altitude = state.pos

            for distance in (2.0, 4.0, 6.0):

                for angle in range(0, 360, 45):

                    rad = math.radians(angle)

                    target = (
                        east + distance*math.cos(rad),
                        north + distance*math.sin(rad),
                        10.0
                    )

                    key = (
                        drone_id,
                        round(target[0]),
                        round(target[1])
                    )

                    if key in self.visited:
                        continue

                    if not self.route_clear(
                        drone_id, state.pos,
                        target, states, governor
                    ):

                        continue

                    gain = self.gain.estimate_region_gain(
                        self.grid,
                        target[1],
                        target[0],
                        radius=20
                    )["estimated_gain_bits"]

                    score = gain / (1 + distance/10)

                    candidates.append({
                        "drone_id": drone_id,
                        "target": target,
                        "gain_bits": gain,
                        "distance_m": distance,
                        "score": score
                    })

        if not candidates:
            return None

        return max(
            candidates,
            key=lambda c: c["score"]
        )

    def complete(self, assignment):

        target = assignment["target"]

        self.visited.add((
            assignment["drone_id"],
            round(target[0]),
            round(target[1])
        ))

        self.completed.append(assignment)

    def report(self):

        return {
            "mapping": self.grid.get_statistics(),
            "map_contributions": self.grid.contributions,
            "scans": self.scan_id,
            "assignments": self.assignments,
            "completed_tasks": self.completed
        }
