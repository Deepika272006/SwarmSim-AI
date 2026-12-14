"""Command Center distributed mapping panel structure tests.
Run: python -m unittest tests.live_mapping_ui_test -v"""
import unittest
from pathlib import Path

PAGE = Path(
    "frontend/geospatial/index.html"
).read_text(encoding="utf-8")


class LiveMappingUiTest(unittest.TestCase):

    def test_panel_markup_present(self):
        for marker in (
            "DISTRIBUTED MAPPING",
            'id="mappingLegend"',
            'id="mappingPanel"'
        ):
            self.assertIn(marker, PAGE)

    def test_legend_distinguishes_cell_classes(self):
        legend = PAGE.split('id="mappingLegend"')[1]
        legend = legend.split('id="mappingPanel"')[0]

        for label in (
            "Free", "Occupied", "Unknown", "Unmapped"
        ):
            self.assertIn(">"+label+"<", legend)

        for color in (
            "#22c55e", "#ef4444", "#eab308", "#64748b"
        ):
            self.assertIn(color, legend)

        self.assertIn("flex-wrap:wrap", legend)

    def test_metric_labels_state_their_scope(self):
        for label in (
            "Observed coverage — full grid",
            "Observed cells — all map evidence",
            "Classified cells — mission area",
            "Grid cells",
            "Unclassified cells",
            "Evidence outside mission area"
        ):
            self.assertIn(label, PAGE)

    def test_heading_and_card_contrast_fixed(self):
        self.assertIn('style.color="#DCEBE0"', PAGE)
        self.assertIn(
            'makeElement("details","event-card")', PAGE
        )
        self.assertIn(
            'summary.style.color=isolatedDrone?', PAGE
        )
        self.assertIn(
            '"#FB7185":"#DCEBE0"', PAGE
        )
        self.assertIn(
            'rgba(251,113,133,.08)', PAGE
        )

    def test_panel_reads_backend_endpoint_only(self):
        block = PAGE.split(
            "// DISTRIBUTED OCCUPANCY MAPPING VISUALIZATION"
        )[1]

        self.assertIn(
            '"/api/missions/"+encodeURIComponent(missionId)+',
            block
        )
        self.assertIn('"/mapping"', block)

        section = block.split(
            "async function scheduleMapping"
        )[0] + block.split(
            "async function scheduleMapping"
        )[1]

        self.assertNotIn(
            "Math.random", section
        )

    def test_request_throttling_and_stale_guards(self):
        block = PAGE.split(
            "// DISTRIBUTED OCCUPANCY MAPPING VISUALIZATION"
        )[1]

        self.assertIn("mappingPollCount%3!==1", block)
        self.assertIn("mappingBusy", block)
        self.assertIn("mappingDone", block)
        self.assertIn("mappingTerminal(", block)
        self.assertIn(
            "generation!==generationSnapshot", block
        )
        self.assertIn(
            "missionSnapshot!==missionId", block
        )
        self.assertIn("document.hidden", block)
        self.assertIn("mappingSignature", block)

    def test_mission_lifecycle_resets_panel(self):
        self.assertGreaterEqual(
            PAGE.count("mappingReset();"), 4
        )
        self.assertIn(
            'renderMappingIdle(\n   "Distributed mapping requires '+
            'a lightweight mission."', PAGE
        )

    def test_contributions_render_from_reported_data(self):
        block = PAGE.split(
            "// DISTRIBUTED OCCUPANCY MAPPING VISUALIZATION"
        )[1]

        for marker in (
            "c.observed_cells",
            "c.occupied_cells",
            "c.uncertain_cells",
            "c.unique_observations",
            "c.completed_scans",
            "c.total_rays",
            "c.total_obstacle_hits",
            "c.coverage_percent",
            "data.totals.free_cells",
            "data.totals.occupied_cells",
            "data.totals.uncertain_cells",
            "data.synchronization",
            "data.readings_available"
        ):
            self.assertIn(marker, block)

        self.assertIn(
            "isolated", block
        )

    def test_lidar_panel_preserved(self):
        for marker in (
            "VIRTUAL LIDAR",
            'id="lidarCanvas"',
            "/lidar?drone_id="
        ):
            self.assertIn(marker, PAGE)


if __name__ == "__main__":
    unittest.main()
