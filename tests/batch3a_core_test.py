import os
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TEMP = tempfile.TemporaryDirectory()
os.environ["SWARMSIM_DEPLOYMENT_DB"] = str(
    Path(TEMP.name) / "test.db"
)

from backend.app.commander import commander_api as ca
from backend.app.deployment import service
from backend.app.deployment.models import DeploymentRequest
from fastapi import HTTPException

COMMAND = (
    "Explore the area using 10 drones at altitude "
    "10 meters with separation 5 meters for 3 cycles."
)


class MissionBindingTests(unittest.TestCase):

    def setUp(self):
        with ca.lock:
            ca.missions.clear()
            ca.active_mission = None

    def deployment(self, fleet=10):
        return service.create(
            DeploymentRequest(
                name="Batch 3A test",
                origin={
                    "latitude": 21.25,
                    "longitude": 75.30
                },
                fleet_size=fleet,
                mode="LIGHTWEIGHT",
                confirmed=True
            )
        )

    def plan(self, dep_id=None):
        return ca.create_plan(
            ca.CommandRequest(
                command=COMMAND,
                deployment_id=dep_id
            )
        )

    def approve(self, mission_id, approved=True):
        return ca.approve_mission(
            mission_id,
            ca.ApprovalRequest(
                approved=approved,
                approve_recovery=True,
                approve_relay=True
            )
        )

    def test_01_mission_binding(self):
        dep = self.deployment()
        plan = self.plan(dep["id"])
        mid = plan["configuration"]["mission_id"]

        self.assertTrue(plan["geospatial"])
        self.assertEqual(
            service.get(dep["id"])["mission_id"], mid
        )
        self.assertEqual(
            service.get(dep["id"])["status"], "BOUND"
        )

    def test_02_invalid_deployment(self):
        with self.assertRaises(HTTPException) as error:
            self.plan("dep_nonexistent")

        self.assertEqual(error.exception.status_code, 404)

    def test_03_duplicate_binding(self):
        dep = self.deployment()
        self.plan(dep["id"])

        with self.assertRaises(HTTPException) as error:
            self.plan(dep["id"])

        self.assertEqual(error.exception.status_code, 409)

    def test_04_fleet_validation(self):
        dep = self.deployment(fleet=5)

        with self.assertRaises(HTTPException) as error:
            self.plan(dep["id"])

        self.assertEqual(error.exception.status_code, 422)

    def test_05_rejection_and_reuse(self):
        dep = self.deployment()
        plan = self.plan(dep["id"])
        mid = plan["configuration"]["mission_id"]

        result = self.approve(mid, False)

        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(
            service.get(dep["id"])["status"], "CONFIRMED"
        )

        new_plan = self.plan(dep["id"])
        self.assertTrue(new_plan["geospatial"])

    def test_06_launch_locking(self):
        dep = self.deployment()
        plan = self.plan(dep["id"])
        mid = plan["configuration"]["mission_id"]

        with patch.object(ca, "Thread") as worker:
            result = self.approve(mid)

            self.assertEqual(result["status"], "STARTING")
            self.assertTrue(result["deployment_locked"])
            self.assertEqual(
                service.get(dep["id"])["status"], "LOCKED"
            )
            worker.return_value.start.assert_called_once()

    def test_07_location_preserved(self):
        dep = self.deployment()
        plan = self.plan(dep["id"])
        mid = plan["configuration"]["mission_id"]

        result = ca.mission_status(mid)

        self.assertEqual(
            result["deployment"]["origin"],
            dep["origin"]
        )

    def test_08_legacy_compatibility(self):
        result = self.plan()
        self.assertFalse(result["geospatial"])
        self.assertIsNone(result["deployment"])

    def test_09_active_mission_protection(self):
        dep = self.deployment()
        plan = self.plan(dep["id"])
        mid = plan["configuration"]["mission_id"]

        ca.active_mission = "another-mission"

        with self.assertRaises(HTTPException) as error:
            self.approve(mid)

        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(
            service.get(dep["id"])["status"], "BOUND"
        )

    def test_10_worker_start_failure(self):
        dep = self.deployment()
        plan = self.plan(dep["id"])
        mid = plan["configuration"]["mission_id"]

        with patch.object(ca, "Thread") as worker:
            worker.return_value.start.side_effect = (
                RuntimeError("Test startup failure")
            )

            with self.assertRaises(HTTPException):
                self.approve(mid)

        self.assertIsNone(ca.active_mission)
        self.assertEqual(
            ca.missions[mid]["status"], "FAILED"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
