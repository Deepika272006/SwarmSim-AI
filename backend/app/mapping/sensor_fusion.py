import math


class SensorFusion:

    def __init__(self, grid):

        self.grid = grid
        self.processed_scans = set()

    def integrate_scan(
        self, drone_id, scan_id,
        north, east, measurements
    ):

        key = (drone_id, scan_id)

        if key in self.processed_scans:

            return {
                "status": "DUPLICATE_SCAN",
                "updated_cells": 0
            }

        free_cells = set()
        occupied_cells = set()

        step = self.grid.resolution / 4

        for measurement in measurements:

            angle = math.radians(
                measurement["angle"]
            )

            distance = measurement["distance"]

            endpoint = self.grid.world_to_grid(
                measurement["north"],
                measurement["east"]
            )

            if measurement["hit"] and endpoint is not None:
                occupied_cells.add(endpoint)

            travelled = 0.0

            while travelled < distance:

                n = north + travelled * math.cos(angle)
                e = east + travelled * math.sin(angle)

                cell = self.grid.world_to_grid(n, e)

                if cell is not None:
                    free_cells.add(cell)

                travelled += step

            if not measurement["hit"] and endpoint is not None:
                free_cells.add(endpoint)

        free_cells -= occupied_cells

        for cells, occupied in [
            (free_cells, False),
            (occupied_cells, True)
        ]:

            for row, col in cells:

                n = (
                    self.grid.origin_north
                    + (row + 0.5) * self.grid.resolution
                )

                e = (
                    self.grid.origin_east
                    + (col + 0.5) * self.grid.resolution
                )

                self.grid.update(
                    drone_id,
                    n,
                    e,
                    occupied,
                    confidence=0.8
                )

        self.processed_scans.add(key)

        return {
            "status": "SCAN_INTEGRATED",
            "free_cells": len(free_cells),
            "occupied_cells": len(occupied_cells),
            "updated_cells": (
                len(free_cells) + len(occupied_cells)
            )
        }
