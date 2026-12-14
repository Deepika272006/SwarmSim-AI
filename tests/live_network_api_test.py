"""Live mesh network and recovery API tests (unittest; no server needed).
Run: python -m unittest tests.live_network_api_test -v"""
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
        mission_id="NETTEST",
        enable_checkpoints=False
    )

    return UnifiedMissionOrchestrator(
        configuration,
        database="data/nettest_missions.db"
    )


def make_entry(orchestrator, status="RUNNING", pending=None):
    return {
        "plan": {},
        "status": status,
        "orchestrator": orchestrator,
        "pending_failure": pending
    }


class LiveNetworkApiTest(unittest.TestCase):

    def setUp(self):
        self.orchestrator = build_orchestrator()
        api.missions.clear()

    def tearDown(self):
        api.missions.clear()

    def call(self, mission):
        return api.mission_network(mission)

    def test_unknown_mission_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            self.call("MISSING")

        self.assertEqual(ctx.exception.status_code, 404)

    def test_inactive_mission_reports_no_readings(self):
        api.missions["M1"] = make_entry(None)

        result = self.call("M1")

        self.assertFalse(result["readings_available"])
        self.assertIsNone(result["mesh"])
        self.assertEqual(result["links"], [])
        self.assertIsNone(result["recovery"])
        self.assertIsNone(result["healing"])
        self.assertEqual(result["events"], [])

    def test_live_mesh_metrics_are_real(self):
        engine = self.orchestrator.engine

        engine.mesh.update(engine.sim.states)

        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        self.assertTrue(result["readings_available"])
        self.assertEqual(result["status"], "RUNNING")

        mesh = result["mesh"]

        for key in (
            "online_drones", "communication_links",
            "connected", "partition_count", "partitions",
            "largest_component", "critical_relays"
        ):
            self.assertIn(key, mesh)

        self.assertEqual(
            mesh["online_drones"],
            engine.mesh.graph.number_of_nodes()
        )
        self.assertEqual(
            len(result["links"]),
            engine.mesh.graph.number_of_edges()
        )
        self.assertEqual(
            mesh["communication_links"],
            len(result["links"])
        )
        self.assertEqual(
            sum(
                len(group)
                for group in mesh["partitions"]
            ),
            mesh["online_drones"]
        )
        self.assertEqual(
            mesh["partition_count"],
            len(mesh["partitions"])
        )

        for link in result["links"]:
            self.assertIn("source", link)
            self.assertIn("destination", link)
            self.assertTrue(
                engine.mesh.graph.has_edge(
                    link["source"], link["destination"]
                )
            )

    def test_roles_communication_and_drone_blocks(self):
        engine = self.orchestrator.engine

        engine.mesh.update(engine.sim.states)

        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        roles = result["roles"]

        for key in (
            "assigned_roles", "active_distribution",
            "role_deficits", "role_recoveries",
            "role_reintegrations"
        ):
            self.assertIn(key, roles)

        self.assertEqual(
            len(roles["assigned_roles"]), 10
        )

        self.assertIn(
            "delivery_ratio_percent",
            result["communication"]
        )

        self.assertEqual(len(result["drones"]), 10)
        self.assertIsInstance(
            result["isolated_drones"], list
        )

    def test_recovery_and_healing_histories_start_real(self):
        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        recovery = result["recovery"]
        healing = result["healing"]

        self.assertEqual(recovery["history"], [])
        self.assertEqual(healing["history"], [])
        self.assertEqual(
            recovery["successful_attempts"] +
            recovery["unsuccessful_attempts"], 0
        )
        self.assertEqual(
            healing["successful_attempts"] +
            healing["unsuccessful_attempts"], 0
        )

        self.assertFalse(result["pending"]["recovery_review"])
        self.assertIsNone(
            result["pending"]["queued_failure_drone"]
        )

    def test_pending_failure_flag_reported(self):
        api.missions["M1"] = make_entry(
            self.orchestrator, pending=7
        )

        result = self.call("M1")

        self.assertEqual(
            result["pending"]["queued_failure_drone"], 7
        )

    def test_recovery_outcome_counts_derive_from_history(self):
        engine = self.orchestrator.engine

        engine.mesh.update(engine.sim.states)

        recovery_history = (
            self.orchestrator.mission.recovery.history
        )
        healing_history = (
            self.orchestrator.mission.healer.history
        )

        recovery_history.append({
            "failed_drones": [4],
            "newly_failed": [4],
            "verified": True,
            "approved": True
        })
        recovery_history.append({
            "failed_drones": [5],
            "newly_failed": [5],
            "verified": True,
            "approved": False
        })
        healing_history.append({
            "partitions_before": [[1], [2]],
            "partitions_after": [[1, 2]],
            "stopped_because": None
        })
        healing_history.append({
            "partitions_before": [[1], [2]],
            "partitions_after": [[1], [2]],
            "stopped_because": "NO_SAFE_RELAY_PATH"
        })

        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        self.assertEqual(
            result["recovery"]["successful_attempts"], 1
        )
        self.assertEqual(
            result["recovery"]["unsuccessful_attempts"], 1
        )
        self.assertEqual(
            result["healing"]["successful_attempts"], 1
        )
        self.assertEqual(
            result["healing"]["unsuccessful_attempts"], 1
        )
        self.assertEqual(
            len(result["recovery"]["history"]), 2
        )
        self.assertEqual(
            len(result["healing"]["history"]), 2
        )

    def test_events_expose_real_engine_records(self):
        api.missions["M1"] = make_entry(self.orchestrator)

        result = self.call("M1")

        events = result["events"]

        self.assertTrue(events)

        for event in events:
            self.assertIn("event", event)
            self.assertIn("phase", event)
            self.assertIn(
                "simulation_time_s", event
            )

        self.assertIn(
            "ENGINE_INITIALIZED",
            [event["event"] for event in events]
        )

    def test_completed_mission_keeps_final_network_state(self):
        engine = self.orchestrator.engine

        engine.mesh.update(engine.sim.states)

        api.missions["M1"] = make_entry(
            self.orchestrator, status="COMPLETED"
        )

        result = self.call("M1")

        self.assertTrue(result["readings_available"])
        self.assertEqual(result["status"], "COMPLETED")
        self.assertIsNotNone(result["mesh"])
        self.assertIsNotNone(result["recovery"])
        self.assertIsNotNone(result["healing"])


if __name__ == "__main__":
    unittest.main()
