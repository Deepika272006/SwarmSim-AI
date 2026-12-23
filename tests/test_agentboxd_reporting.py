import unittest
from unittest.mock import patch, MagicMock
from urllib.parse import urlparse
from integrations.agentboxd_reporting import send_report, summarize, wait_for_terminal, request_json, RENDER_BASE

RECORD = {"mission_id": "m1", "status": "COMPLETED",
          "telemetry": {"phase": "COMPLETED", "completed_cycle_records": 2,
                        "drones": [{"failed": True}, {"failed": False}],
                        "recovery_history": [{}], "network_healing": [{}, {}],
                        "environment": {"coverage_percent": 16.8, "observed_cell_count": 6720},
                        "configuration": {"private": "never send"}}}
CONFIG = {r: {"id": r, "address": r + "@example.test"} for r in ("mission", "health", "mapping", "reporting")}

class ReportingTests(unittest.TestCase):
    def test_summary(self):
        s = summarize(RECORD)
        self.assertEqual(s["health"]["failed_count"], 1)
        self.assertEqual(s["health"]["network_healing_records"], 2)
        self.assertEqual(s["mapping"]["coverage_percent"], 16.8)
        self.assertNotIn("private", str(s))
    def test_missing_telemetry(self):
        self.assertIsNone(summarize({"status": "FAILED"})["health"]["failed_count"])
    def test_read_only_fetch(self):
        def fetch(url):
            self.assertEqual(url, "http://127.0.0.1:8000/api/missions/m1")
            return RECORD
        self.assertEqual(wait_for_terminal("m1", 8000, 1, fetch), RECORD)
    def test_render_fetch(self):
        def fetch(url):
            self.assertEqual(url, RENDER_BASE + "/api/missions/m1")
            return RECORD
        self.assertEqual(wait_for_terminal("m1", 8000, 1, fetch, render=True), RECORD)
    def test_render_auth_scope(self):
        with self.assertRaises(ValueError):
            request_json("https://example.test/api/missions/m1", basic_auth=("user", "pass"))
        with self.assertRaises(ValueError):
            request_json(RENDER_BASE + "/api/missions/m1", basic_auth=("user", "pass"), payload={})
        with self.assertRaises(ValueError):
            request_json(RENDER_BASE + "/api/missions/m1", basic_auth=("user", "pass"), key="agentboxd-key")
    def test_render_auth_header_get_only(self):
        with patch("integrations.agentboxd_reporting.build_opener") as opener:
            response = MagicMock()
            response.read.return_value = b'{"mission_id":"m1"}'
            opener.return_value.open.return_value.__enter__.return_value = response
            request_json(RENDER_BASE + "/api/missions/m1", basic_auth=("user", "pass"))
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.get_method(), "GET")
            self.assertEqual(req.get_header("Authorization"), "Basic dXNlcjpwYXNz")
            self.assertIsNone(req.data)
    def test_real_receipt_required_and_draft_only(self):
        sent, drafts = [], []
        def api(url, **kwargs):
            path = urlparse(url).path
            if path.endswith("/messages/send"):
                sent.append(kwargs["payload"])
                return {"status": "queued"}
            if path.endswith("/messages/wait"):
                return {"data": {"channel": "agent", "agent": {"verified": True},
                                 "data": sent[-1]["data"]}}
            if path.endswith("/drafts"):
                drafts.append(kwargs["payload"])
                return {"id": "draft-1"}
            self.fail("Unexpected route: " + path)
        self.assertEqual(send_report(RECORD, CONFIG, "test", "human@example.test", api=api, source="Render-hosted simulator")["id"], "draft-1")
        self.assertEqual(len(sent), 3)
        self.assertEqual(len(drafts), 1)
        self.assertIn("Source: Render-hosted simulator", drafts[0]["text"])
        self.assertIn("Mission ID: m1", drafts[0]["text"])
        self.assertNotIn("private", str(sent))
    def test_unverified_receipt_stops(self):
        calls = []
        def api(url, **kwargs):
            calls.append(url)
            return {"data": None}
        with self.assertRaises(RuntimeError):
            send_report(RECORD, CONFIG, "test", "human@example.test", api=api)
        self.assertEqual(len(calls), 2)
    def test_not_terminal(self):
        with self.assertRaises(ValueError):
            send_report({"status": "RUNNING"}, CONFIG, "test", "human@example.test")

if __name__ == "__main__":
    unittest.main()
