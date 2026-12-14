"""Live virtual LiDAR API tests (unittest; no network or server needed).
Run: python -m unittest tests.live_lidar_api_test -v"""
import unittest

from fastapi import HTTPException

from backend.app.commander import commander_api as api
from backend.app.mission.coordinate_converter import (
    CoordinateConverter
)
from backend.app.mission.unified_mission_engine import (
    UnifiedMissionEngine
)


class StubOrchestrator:

    def __init__(self, engine):
        self.engine = engine


def build_engine():

    engine = UnifiedMissionEngine(
        CoordinateConverter(47.3979709, 8.5461636),
        reference_altitude=488.218,
        mission_altitude=10.0,
        minimum_separation=5.0,
        continuous_mode=True,
        autonomous_exploration=True
    )

    engine.phase = "MAPPING"

    for state in engine.sim.states.values():
        state.armed = True
        state.altitude = 10.0

    return engine


def make_entry(engine, status="RUNNING"):
    return {
        "plan": {},
        "status": status,
        "orchestrator": StubOrchestrator(engine)
    }


class LiveLidarApiTest(unittest.TestCase):

    def setUp(self):
        self.engine = build_engine()
        api.missions.clear()

    def tearDown(self):
        api.missions.clear()

    def call(self, mission, drone):
        return api.mission_lidar(mission, drone)

    def test_unknown_mission_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            self.call("MISSING", 1)

        self.assertEqual(ctx.exception.status_code, 404)

    def test_invalid_drone_rejected(self):
        api.missions["M1"] = make_entry(self.engine)

        with self.assertRaises(HTTPException) as ctx:
            self.call("M1", 11)

        self.assertEqual(ctx.exception.status_code, 400)

    def test_inactive_mission_has_no_readings(self):
        api.missions["M1"] = {
            "plan": {},
            "status": "AWAITING_APPROVAL",
            "orchestrator": None
        }

        result = self.call("M1", 3)

        self.assertEqual(
            result["sensor"]["status"], "MISSION_INACTIVE"
        )
        self.assertFalse(result["sensor"]["readings_available"])
        self.assertEqual(result["rays"], [])

    def test_failed_drone_has_no_readings(self):
        api.missions["M1"] = make_entry(self.engine)
        self.engine.sim.states[4].failed = True

        result = self.call("M1", 4)

        self.assertEqual(
            result["sensor"]["status"], "DRONE_FAILED"
        )
        self.assertFalse(result["sensor"]["readings_available"])
        self.assertEqual(result["rays"], [])

    def test_grounded_drone_has_no_readings(self):
        api.missions["M1"] = make_entry(self.engine)
        self.engine.sim.states[2].altitude = 0.0

        result = self.call("M1", 2)

        self.assertEqual(
            result["sensor"]["status"], "DRONE_NOT_AIRBORNE"
        )
        self.assertEqual(result["rays"], [])

    def test_landing_phase_has_no_readings(self):
        api.missions["M1"] = make_entry(self.engine)
        self.engine.phase = "LANDING"

        result = self.call("M1", 1)

        self.assertEqual(
            result["sensor"]["status"], "PHASE_INACTIVE"
        )
        self.assertEqual(result["rays"], [])

    def test_active_scan_reports_real_rays(self):
        api.missions["M1"] = make_entry(self.engine)

        state = self.engine.sim.states[5]
        state.north = 30.0
        state.east = 20.0

        result = self.call("M1", 5)

        sensor = result["sensor"]

        self.assertEqual(sensor["status"], "ACTIVE")
        self.assertTrue(sensor["readings_available"])
        self.assertEqual(sensor["max_range_m"], 20.0)
        self.assertEqual(sensor["angular_resolution_deg"], 5)
        self.assertEqual(sensor["ray_count"], 72)
        self.assertEqual(len(result["rays"]), 72)

        for ray in result["rays"]:
            self.assertTrue(
                0 <= ray["distance_m"] <= sensor["max_range_m"]
            )

        hits = [r for r in result["rays"] if r["hit"]]

        self.assertGreater(len(hits), 0)
        self.assertEqual(
            result["obstacle_hits"], len(hits)
        )
        self.assertEqual(
            result["nearest_obstacle_m"],
            min(r["distance_m"] for r in hits)
        )

        environment = self.engine.environment

        for ray in hits:
            self.assertTrue(
                environment.is_occupied(
                    ray["north"], ray["east"]
                )
            )

        for ray in result["rays"]:
            if not ray["hit"]:
                self.assertFalse(
                    environment.is_occupied(
                        ray["north"], ray["east"]
                    )
                )

    def test_environment_block_and_mapper_metrics(self):
        api.missions["M1"] = make_entry(self.engine)

        result = self.call("M1", 7)

        environment = result["environment"]

        self.assertIn(environment["source"],
                      ("synthetic", "OpenStreetMap"))
        self.assertIn(
            environment["profile"], ("legacy", "urban")
        )
        self.assertGreater(environment["obstacle_count"], 0)

        mapper = result["mapper"]

        self.assertEqual(mapper["drone_id"], 7)
        self.assertIn("completed_scans", mapper)
        self.assertIn("total_rays", mapper)
        self.assertIn("total_obstacle_hits", mapper)


if __name__ == "__main__":
    unittest.main()
