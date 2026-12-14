"""Command Center mesh network and recovery panel structure tests.
Run: python -m unittest tests.live_network_ui_test -v"""
import unittest
from pathlib import Path

PAGE = Path(
    "frontend/geospatial/index.html"
).read_text(encoding="utf-8")

NETWORK_BLOCK = PAGE.split(
    "// LIVE MESH NETWORK AND SELF-HEALING VISUALIZATION"
)[1]


class LiveNetworkUiTest(unittest.TestCase):

    def test_panel_markup_present(self):
        for marker in (
            "MESH NETWORK",
            'id="networkPanel"'
        ):
            self.assertIn(marker, PAGE)

    def test_links_use_backend_topology_when_available(self):
        self.assertIn("meshState.available", PAGE)
        self.assertIn("meshState.links", PAGE)
        self.assertIn("meshState.partitionCount", PAGE)
        self.assertIn('"/network"', NETWORK_BLOCK)
        self.assertIn(
            "useMesh?\n  meshState.partitionCount:partitions",
            PAGE
        )

        self.assertIn(
            'id="partitionsNote"', PAGE
        )
        self.assertIn(
            "*Backend mesh topology (live communication graph)",
            PAGE
        )
        self.assertIn(
            "*Estimated proximity network", PAGE
        )

    def test_network_panel_reports_backend_fields_only(self):
        for marker in (
            "mesh.online_drones",
            "mesh.communication_links",
            "mesh.partition_count",
            "mesh.largest_component",
            "mesh.pair_reachability_percent",
            "mesh.critical_relays",
            "roles.active_distribution?.RELAY",
            "roles.role_deficits?.RELAY",
            "communication.delivery_ratio_percent",
            "data.isolated_drones",
            "data.pending?.recovery_review"
        ):
            self.assertIn(marker, NETWORK_BLOCK)

        self.assertNotIn(
            "Math.random", NETWORK_BLOCK
        )

    def test_outcomes_distinguish_success_failure_pending(self):
        for marker in (
            "function recoveryOutcome(",
            "function healingOutcome(",
            "function outcomeColor(",
            '"SUCCESSFUL"',
            '"UNSUCCESSFUL"',
            '"PENDING"',
            '"INCOMPLETE"',
            '"REJECTED"',
            '"FAILED"'
        ):
            self.assertIn(marker, NETWORK_BLOCK)

    def test_before_after_partitions_and_completeness(self):
        for marker in (
            "record.partitions_before?.length",
            "record.partitions_after?.length",
            "record.completeness_before_percent",
            "record.completeness_after_percent"
        ):
            self.assertIn(marker, NETWORK_BLOCK)

    def test_recovery_cards_are_collapsible(self):
        self.assertIn(
            'makeElement("details","event-card")',
            NETWORK_BLOCK
        )
        self.assertIn(
            '"summary","summary-title",\n   "Recovery — "',
            NETWORK_BLOCK
        )
        self.assertIn(
            '"Network healing — partitions "',
            NETWORK_BLOCK
        )
        self.assertIn(
            '"Mission timeline — "+events.length',
            NETWORK_BLOCK
        )
        self.assertIn(
            "outcomeColor(outcome)", NETWORK_BLOCK
        )

    def test_request_throttling_and_stale_guards(self):
        self.assertIn("networkPollCount%3!==2", PAGE)
        self.assertIn("networkBusy", PAGE)
        self.assertIn("networkDone", PAGE)
        self.assertIn("networkSignature", PAGE)
        self.assertIn(
            "generation!==generationSnapshot", PAGE
        )
        self.assertIn(
            "missionSnapshot!==missionId", PAGE
        )
        self.assertIn("document.hidden", PAGE)

    def test_lifecycle_resets_and_final_stats_kept(self):
        self.assertGreaterEqual(
            PAGE.count("networkReset();"), 4
        )
        self.assertIn("networkLast=data;", PAGE)
        self.assertIn(
            "renderRecoveryPanel(data)", PAGE
        )
        self.assertIn(
            "mappingTerminal(data.status)", PAGE
        )

    def test_existing_panels_preserved(self):
        for marker in (
            "VIRTUAL LIDAR",
            'id="lidarCanvas"',
            "DISTRIBUTED MAPPING",
            'id="mappingPanel"',
            "RECOVERY & RELAY HISTORY",
            "MISSION EVENTS"
        ):
            self.assertIn(marker, PAGE)

    def test_final_ui_corrections(self):
        for marker in (
            "function outcomeBorderStyle(",
            '"4px dashed "',
            '"INCOMPLETE")return "#FFD229"',
            '"REJECTED")return "#fbbf24"',
            "outcomeBorderStyle(outcome)+",
            "function updateFailureConfirmation(",
            "failureQueuedDrone",
            "Recovery verified and approved.",
            "Recovery review pending.",
            "function operationalAirborne(",
            "drones.filter(operationalAirborne).length",
            "Airborne (operational)",
            "Airborne drones (operational)",
            "Assigned relay-role drones",
            "Active relay drones"
        ):
            self.assertIn(marker, PAGE)

        self.assertIn(
            'd.in_air??(d.altitude>0.5&&d.armed)', PAGE
        )


if __name__ == "__main__":
    unittest.main()
