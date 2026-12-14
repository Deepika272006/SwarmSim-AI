"""Distributed occupancy mapping API tests (unittest; no server needed).
Run: python -m unittest tests.live_mapping_api_test -v"""
import unittest

from fastapi import HTTPException

from backend.app.commander import commander_api as api
from backend.app.mission.mission_configuration import (
    MissionConfiguration
)
from backend.app.mission.unified_mission_orchestrator import (
    UnifiedMissionOrchestrator
)


def build_orchestrator():

    configuration = MissionConfiguration(
        mission_id="MAPTEST",
        enable_checkpoints=False
    )

    return UnifiedMissionOrchestrator(
        configuration,
        database="data/maptest_missions.db"
    )


def airborne(engine):

    engine.phase = "MAPPING"

    for state in engine.sim.states.values():
        state.armed = True
        state.altitude = 10.0


def make_entry(orchestrator, status="RUNNING"):
    return {
        "plan": {},
        "status": status,
        "orchestrator": orchestrator
    }


class LiveMappingApiTest(unittest.TestCase):

    def setUp(self):
        self.orchestrator = build_orchestrator()
        airborne(self.orchestrator.engine)
        api.missions.clear()

    def tearDown(self):
        api.missions.clear()

    def call(self, mission):
        return api.mission_mapping(mission)

    def test_unknown_mission_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            self.call("MISSING")

        self.assertEqual(ctx.exception.status_code, 404)

    def test_inactive_mission_reports_no_readings(self):
        api.missions["M1"] = {
            "plan": {},
            "status": "AWAITING_APPROVAL",
            "orchestrator": None
        }

        result = self.call("M1")

        self.assertFalse(result["readings_available"])
        self.assertIsNone(result["totals"])
        self.assertEqual(result["contributions"], [])
        self.assertIsNone(result["synchronization"])

    def test_live_mapping_reports_real_grid_data(self):
        engine = self.orchestrator.engine

        engine.collect_continuous_scans()
        engine.gossip.tick(engine.sim.simulation_time)
        engine.gossip.tick(engine.sim.simulation_time + 3.0)

        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        self.assertTrue(result["readings_available"])
        self.assertEqual(
            result["status"], "RUNNING"
        )
        self.assertEqual(result["phase"], "MAPPING")
        self.assertEqual(
            result["mapping_mode"], "CONTINUOUS"
        )

        environment = result["environment"]

        self.assertIn(
            environment["source"],
            ("synthetic", "OpenStreetMap")
        )
        self.assertGreater(environment["obstacle_count"], 0)

        snapshot_environment = (
            self.orchestrator.snapshot()["environment"]
        )

        self.assertEqual(
            result["observed_cell_count"],
            snapshot_environment["observed_cell_count"]
        )
        self.assertEqual(
            result["coverage_percent"],
            snapshot_environment["coverage_percent"]
        )

        totals = result["totals"]

        self.assertEqual(
            totals["merged_cells"],
            len(
                snapshot_environment["observed_cells"]
            )
        )
        self.assertEqual(
            totals["free_cells"] +
            totals["occupied_cells"] +
            totals["uncertain_cells"],
            totals["merged_cells"]
        )
        self.assertEqual(
            totals["grid_cells"], 40000
        )
        self.assertEqual(
            totals["unclassified_cells"], 0
        )
        self.assertEqual(
            totals["unclassified_cells"],
            totals["merged_cells"] -
            totals["free_cells"] -
            totals["occupied_cells"] -
            totals["uncertain_cells"]
        )
        self.assertEqual(
            totals["evidence_outside_mission_area"],
            max(
                0,
                result["observed_cell_count"] -
                totals["merged_cells"]
            )
        )
        self.assertLessEqual(
            totals["merged_cells"],
            result["observed_cell_count"]
        )

        contributions = result["contributions"]

        self.assertEqual(len(contributions), 10)

        observed = [
            c["observed_cells"]
            for c in contributions
        ]

        self.assertGreaterEqual(
            sum(observed), totals["merged_cells"]
        )
        self.assertGreaterEqual(
            totals["merged_cells"], max(observed)
        )

        for contribution in contributions:
            for key in (
                "observed_cells", "occupied_cells",
                "free_cells", "uncertain_cells",
                "unique_observations",
                "completed_scans", "total_rays",
                "total_obstacle_hits"
            ):
                self.assertIsInstance(
                    contribution[key], int
                )

    def test_failed_drone_flagged_in_contributions(self):
        engine = self.orchestrator.engine

        engine.collect_continuous_scans()

        engine.sim.states[6].failed = True

        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        by_id = {
            c["drone_id"]: c
            for c in result["contributions"]
        }

        self.assertTrue(by_id[6]["failed"])
        self.assertFalse(by_id[3]["failed"])

    def test_completed_mission_keeps_final_mapping(self):
        engine = self.orchestrator.engine

        engine.collect_continuous_scans()

        api.missions["M1"] = make_entry(
            self.orchestrator, status="COMPLETED"
        )

        result = self.call("M1")

        self.assertTrue(result["readings_available"])
        self.assertEqual(
            result["status"], "COMPLETED"
        )
        self.assertEqual(len(result["contributions"]), 10)

        final_environment = (
            self.orchestrator.snapshot()["environment"]
        )

        self.assertEqual(
            result["observed_cell_count"],
            final_environment["observed_cell_count"]
        )
        self.assertEqual(
            result["totals"]["merged_cells"],
            len(final_environment["observed_cells"])
        )
        self.assertIsNotNone(result["synchronization"])

    def test_synchronization_metrics_reported(self):
        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        sync = result["synchronization"]

        self.assertIsNotNone(sync)

        for key in (
            "rounds", "online_drones",
            "unique_online_observations",
            "fully_synchronized_drones",
            "observation_completeness_percent",
            "converged"
        ):
            self.assertIn(key, sync)

        self.assertEqual(sync["online_drones"], 10)


if __name__ == "__main__":
    unittest.main()
