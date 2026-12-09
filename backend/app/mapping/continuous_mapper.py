import math
import time


class ContinuousMapper:

    def __init__(
        self,
        grid,
        lidar,
        fusion,
        converter,
        movement_threshold=1.0,
        scan_interval=2.0
    ):

        self.grid = grid
        self.lidar = lidar
        self.fusion = fusion
        self.converter = converter

        self.movement_threshold = movement_threshold
        self.scan_interval = scan_interval

        self.last_positions = {}
        self.last_scan_times = {}
        self.scan_counts = {}
        self.total_scans = 0

    def update(self, agents):

        now = time.monotonic()

        results = {
            "integrated": 0,
            "stationary": 0,
            "unavailable": 0,
            "rate_limited": 0,
            "updated_cells": 0
        }

        for drone_id, agent in agents.items():

            if (
                not agent.connected
                or agent.last_heartbeat == 0
                or agent.heartbeat_age() > 2.0
            ):
                results["unavailable"] += 1
                continue

            north, east = self.converter.global_to_local(
                agent.latitude,
                agent.longitude
            )

            if not all(
                math.isfinite(v)
                for v in (north, east)
            ):
                results["unavailable"] += 1
                continue

            previous = self.last_positions.get(drone_id)

            if previous is not None:

                movement = math.hypot(
                    north - previous[0],
                    east - previous[1]
                )

                if movement < self.movement_threshold:
                    results["stationary"] += 1
                    continue

            last_time = self.last_scan_times.get(
                drone_id, float("-inf")
            )

            if now - last_time < self.scan_interval:
                results["rate_limited"] += 1
                continue

            scan_id = self.scan_counts.get(
                drone_id, 0
            ) + 1

            measurements = self.lidar.scan(
                north, east
            )

            result = self.fusion.integrate_scan(
                drone_id,
                scan_id,
                north,
                east,
                measurements
            )

            if result["status"] != "SCAN_INTEGRATED":
                continue

            self.last_positions[drone_id] = (
                north, east
            )

            self.last_scan_times[drone_id] = now
            self.scan_counts[drone_id] = scan_id
            self.total_scans += 1

            results["integrated"] += 1
            results["updated_cells"] += result[
                "updated_cells"
            ]

        return results
