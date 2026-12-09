import math

from backend.app.mapping.occupancy_grid import (
    OccupancyGrid
)

from backend.app.mapping.sensor_fusion import (
    SensorFusion
)

from backend.app.mapping.virtual_lidar import (
    VirtualLiDAR
)

from backend.app.communication.distributed_map import (
    DistributedMap
)


class DistributedGridAdapter:

    def __init__(self, local_map):

        self.local_map = local_map

        self.geometry = OccupancyGrid(
            width=200,
            height=200,
            resolution=1.0,
            origin_north=-50,
            origin_east=-50
        )

        self.resolution = self.geometry.resolution

        self.origin_north = (
            self.geometry.origin_north
        )

        self.origin_east = (
            self.geometry.origin_east
        )

        if (
            local_map.height != self.geometry.rows
            or local_map.width != self.geometry.cols
        ):

            raise ValueError(
                "Distributed map geometry mismatch"
            )

    def world_to_grid(self, north, east):

        return self.geometry.world_to_grid(
            north, east
        )

    def update(
        self,
        drone_id,
        north,
        east,
        occupied,
        confidence=0.8
    ):

        if drone_id != self.local_map.drone_id:

            raise ValueError(
                "Incorrect observation source"
            )

        cell = self.world_to_grid(
            north, east
        )

        if cell is None:
            return False

        row, col = cell

        self.local_map.observe(
            row=row,
            col=col,
            occupied=occupied,
            confidence=confidence
        )

        return True


class DistributedLiDARMapper:

    def __init__(
        self,
        drone_id,
        environment,
        local_map=None
    ):

        self.drone_id = drone_id
        self.environment = environment

        self.local_map = (
            local_map
            if local_map is not None
            else DistributedMap(drone_id)
        )

        if self.local_map.drone_id != drone_id:

            raise ValueError(
                "Map identity mismatch"
            )

        self.lidar = VirtualLiDAR(
            environment,
            max_range=20.0,
            angular_resolution=5,
            step_size=0.25
        )

        self.adapter = DistributedGridAdapter(
            self.local_map
        )

        self.fusion = SensorFusion(
            self.adapter
        )

        self.scan_sequence = 0
        self.completed_scans = 0
        self.total_rays = 0
        self.total_hits = 0

    def scan(
        self,
        north,
        east,
        scan_id=None
    ):

        if not all(
            math.isfinite(value)
            for value in (north, east)
        ):

            raise ValueError(
                "Invalid scan position"
            )

        if self.adapter.world_to_grid(
            north, east
        ) is None:

            raise ValueError(
                "Scan position outside map"
            )

        if self.environment.is_occupied(
            north, east
        ):

            raise ValueError(
                "Scan position inside obstacle"
            )

        if scan_id is None:

            self.scan_sequence += 1

            scan_id = (
                f"AUTO-{self.scan_sequence:08d}"
            )

        elif (
            not isinstance(scan_id, str)
            or not scan_id
            or scan_id.startswith("AUTO-")
        ):

            raise ValueError(
                "Invalid explicit scan ID"
            )

        key = (
            self.drone_id,
            scan_id
        )

        if key in self.fusion.processed_scans:

            return {
                "status": "DUPLICATE_SCAN",
                "drone_id": self.drone_id,
                "scan_id": scan_id,
                "updated_cells": 0,
                "new_observations": 0
            }

        before = len(
            self.local_map.observations
        )

        measurements = self.lidar.scan(
            north, east
        )

        result = self.fusion.integrate_scan(
            self.drone_id,
            scan_id,
            north,
            east,
            measurements
        )

        after = len(
            self.local_map.observations
        )

        hits = sum(
            measurement["hit"]
            for measurement in measurements
        )

        self.completed_scans += 1
        self.total_rays += len(measurements)
        self.total_hits += hits

        return {
            **result,
            "drone_id": self.drone_id,
            "scan_id": scan_id,
            "north": north,
            "east": east,
            "ray_count": len(measurements),
            "obstacle_hits": hits,
            "new_observations": after - before
        }

    def metrics(self):

        return {
            "drone_id": self.drone_id,
            "completed_scans":
                self.completed_scans,
            "total_rays":
                self.total_rays,
            "total_obstacle_hits":
                self.total_hits,
            "map": self.local_map.metrics()
        }
