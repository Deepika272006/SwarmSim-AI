"""Command Center virtual LiDAR panel structure tests.
Run: python -m unittest tests.live_lidar_ui_test -v"""
import unittest
from pathlib import Path

PAGE = Path(
    "frontend/geospatial/index.html"
).read_text(encoding="utf-8")


class LiveLidarUiTest(unittest.TestCase):

    def test_panel_markup_present(self):
        for marker in (
            "VIRTUAL LIDAR",
            'id="lidarDrone"',
            'id="lidarCanvas"',
            'id="lidarDetails"'
        ):
            self.assertIn(marker, PAGE)

    def test_drone_options_d01_to_d10_generated(self):
        self.assertIn('"lidarDrone").append(o)', PAGE)
        self.assertIn(
            '"D"+String(i).padStart(2,"0")', PAGE
        )

    def test_panel_reads_backend_endpoint_only(self):
        self.assertIn(
            '/lidar?drone_id="+number', PAGE
        )
        self.assertNotIn("Math.random", PAGE.split(
            "// LIVE VIRTUAL LIDAR VISUALIZATION"
        )[1].split("function renderHistory")[0]
        )

    def test_selection_stays_synchronized(self):
        self.assertIn(
            '$("lidarDrone").value=Number(id.slice(1))',
            PAGE
        )
        self.assertIn(
            'selectDrone(id)', PAGE
        )

    def test_panel_renders_only_reported_status(self):
        block = PAGE.split(
            "// LIVE VIRTUAL LIDAR VISUALIZATION"
        )[1]

        for marker in (
            "data.sensor.readings_available",
            "data.sensor.max_range_m",
            "data.obstacle_hits",
            "data.nearest_obstacle_m",
            "data.mapper.completed_scans"
        ):
            self.assertIn(marker, block)

        self.assertIn(
            "lidarIdle", block
        )


if __name__ == "__main__":
    unittest.main()
