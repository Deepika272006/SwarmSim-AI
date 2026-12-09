"""Deployment backend tests (unittest; no pytest/httpx needed).
Run: python -m unittest tests.deployment_test -v"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest

from pydantic import ValidationError

from backend.app.deployment import geo, service
from backend.app.deployment.models import BoundarySpec, DeploymentRequest
from backend.app.deployment.service import DeploymentError
from backend.app.deployment.store import Store

INSIDE = {"Thanjavur": (10.787, 79.1378), "Delhi": (28.6139, 77.209), "Bengaluru": (12.9716, 77.5946),
          "Chopda": (21.25, 75.30), "Kolkata": (22.5726, 88.3639), "Mumbai": (19.076, 72.8777),
          "Chennai": (13.0827, 80.2707), "Kochi": (9.9312, 76.2673), "Guwahati": (26.1445, 91.7362),
          "Srinagar": (34.0837, 74.7973), "Jaipur": (26.9124, 75.7873), "Port Blair": (11.6234, 92.7265)}
OUTSIDE = {"Zurich": (47.3769, 8.5417), "Karachi": (24.8607, 67.0011), "Kathmandu": (27.7172, 85.324),
           "Dhaka": (23.8103, 90.4125), "Colombo": (6.9271, 79.8612), "Null Island": (0.0, 0.0)}


def req(lat=10.787, lon=79.1378, **kw):
    d = dict(name="Test", origin={"latitude": lat, "longitude": lon}, confirmed=True)
    d.update(kw)
    return DeploymentRequest(**d)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        service.set_store(Store(os.path.join(self.tmp, "d.db")))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Region(Base):
    def test_cities(self):
        for n, (a, o) in INSIDE.items():
            self.assertTrue(service.validate_location(a, o)["valid"], n)
        for n, (a, o) in OUTSIDE.items():
            self.assertFalse(service.validate_location(a, o)["valid"], n)

    def test_source_reported(self):
        self.assertIn(service.validate_location(10.78, 79.13)["region_source"], ("approximate_outline",) )


class Geo(unittest.TestCase):
    def test_roundtrip(self):
        for lat, lon in [(10.787, 79.1378), (34.0, 74.8), (8.1, 77.5)]:
            la, lo = geo.enu_to_geodetic(lat, lon, 123.4, -87.6)
            e, n = geo.geodetic_to_enu(lat, lon, la, lo)
            self.assertAlmostEqual(e, 123.4, places=6)
            self.assertAlmostEqual(n, -87.6, places=6)

    def test_distance_agrees_with_haversine(self):
        la, lo = geo.enu_to_geodetic(21.25, 75.3, 1000, 1000)
        self.assertAlmostEqual(geo.haversine_m(21.25, 75.3, la, lo), 1414.2, delta=3)

    def test_rejects_nan(self):
        with self.assertRaises(ValueError):
            geo.enu_to_geodetic(10, 79, float("nan"), 0)
        with self.assertRaises(ValueError):
            geo.geodetic_to_enu(10, 79, float("inf"), 0)

    def test_js_parity(self):
        if not shutil.which("node"):
            self.skipTest("node not available")
        js = os.path.join(os.path.dirname(__file__), "..", "frontend", "geospatial", "shared", "geo.js")
        code = ("require(%s);const r=globalThis.SwarmGeo.enuToGeodetic(21.25,75.3,333.3,-444.4);"
                "const b=globalThis.SwarmGeo.geodeticToEnu(21.25,75.3,r.latitude,r.longitude);"
                "console.log(JSON.stringify([r.latitude,r.longitude,b.east,b.north]))") % json.dumps(os.path.abspath(js))
        out = json.loads(subprocess.check_output(["node", "-e", code]))
        la, lo = geo.enu_to_geodetic(21.25, 75.3, 333.3, -444.4)
        self.assertAlmostEqual(out[0], la, places=10)
        self.assertAlmostEqual(out[1], lo, places=10)
        self.assertAlmostEqual(out[2], 333.3, places=5)

    def test_polygon_helpers(self):
        sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertEqual(geo.polygon_area_m2(sq), 100)
        self.assertTrue(geo.polygon_is_simple(sq))
        self.assertFalse(geo.polygon_is_simple([(0, 0), (10, 10), (10, 0), (0, 10)]))


class Deploy(Base):
    def test_requires_confirmation_and_origin(self):
        with self.assertRaises(DeploymentError) as c:
            service.create(req(confirmed=False))
        self.assertEqual(c.exception.code, "CONFIRMATION_REQUIRED")
        with self.assertRaises(DeploymentError) as c:
            service.create(DeploymentRequest(name="x", confirmed=True))
        self.assertEqual(c.exception.code, "ORIGIN_REQUIRED")

    def test_outside_region_rejected(self):
        with self.assertRaises(DeploymentError) as c:
            service.create(req(47.3769, 8.5417))
        self.assertEqual(c.exception.code, "OUTSIDE_SUPPORTED_REGION")

    def test_pydantic_range_and_nan(self):
        for lat in (91, -91):
            with self.assertRaises(ValidationError):
                req(lat, 79)
        with self.assertRaises(ValidationError):
            req(float("nan"), 79)
        with self.assertRaises(ValidationError):
            req(10, 79, fleet_size=11)

    def test_circle_rectangle_polygon_areas(self):
        c = {"latitude": 21.25, "longitude": 75.3}
        r = service.create(req(21.25, 75.3, boundary={"type": "circle", "center": c, "radius_m": 200}))
        self.assertAlmostEqual(r["boundary_metrics"]["area_m2"], 125663.71, delta=1)
        self.assertEqual(r["boundary_enforcement"], "VISUALIZATION_ONLY")
        self.assertIn("Visualization-only mission boundary", r["labels"])
        r = service.create(req(21.25, 75.3, boundary={"type": "rectangle", "center": c, "width_m": 400, "height_m": 300}))
        self.assertEqual(r["boundary_metrics"]["area_m2"], 120000)
        poly = [geo.enu_to_geodetic(21.25, 75.3, e, n) for e, n in [(-100, -100), (100, -100), (100, 100), (-100, 100)]]
        r = service.create(req(21.25, 75.3, boundary={"type": "polygon", "vertices": [{"latitude": a, "longitude": o} for a, o in poly]}))
        self.assertAlmostEqual(r["boundary_metrics"]["area_m2"], 40000, delta=5)

    def test_boundary_rules(self):
        c = {"latitude": 21.25, "longitude": 75.3}
        la, lo = geo.enu_to_geodetic(21.25, 75.3, 5000, 0)
        bad = [
            {"type": "circle", "center": c, "radius_m": 1},                      # too small
            {"type": "circle", "center": c, "radius_m": 9000},                   # too large
            {"type": "circle", "center": {"latitude": la, "longitude": lo}, "radius_m": 100},  # origin outside
        ]
        for b in bad:
            with self.assertRaises(DeploymentError, msg=str(b)):
                service.create(req(21.25, 75.3, boundary=b))
        bow = [geo.enu_to_geodetic(21.25, 75.3, e, n) for e, n in [(-50, -50), (50, 50), (50, -50), (-50, 50)]]
        with self.assertRaises(DeploymentError) as ctx:
            service.create(req(21.25, 75.3, boundary={"type": "polygon", "vertices": [{"latitude": a, "longitude": o} for a, o in bow]}))
        self.assertEqual(ctx.exception.code, "INVALID_BOUNDARY")
        with self.assertRaises(ValidationError):
            BoundarySpec(type="circle")

    def test_hybrid_origin_fixed(self):
        r = service.create(DeploymentRequest(name="h", mode="HYBRID", confirmed=True))
        self.assertAlmostEqual(r["origin"]["latitude"], 47.3979709)
        with self.assertRaises(DeploymentError) as c:
            service.create(req(10.787, 79.1378, mode="HYBRID"))
        self.assertEqual(c.exception.code, "HYBRID_ORIGIN_FIXED")

    def test_demo_not_launchable(self):
        r = service.create(req(mode="DEMO"))
        with self.assertRaises(DeploymentError) as c:
            service.bind(r["id"], "m1")
        self.assertEqual(c.exception.code, "DEMO_NOT_LAUNCHABLE")


class Locking(Base):
    def test_lifecycle_and_locking(self):
        d = service.create(req())
        with self.assertRaises(DeploymentError) as c:      # lock before bind
            service.lock(d["id"], "m1")
        self.assertEqual(c.exception.code, "NOT_BOUND_TO_MISSION")
        self.assertEqual(service.bind(d["id"], "m1")["status"], "BOUND")
        self.assertEqual(service.bind(d["id"], "m1")["status"], "BOUND")   # idempotent
        with self.assertRaises(DeploymentError) as c:
            service.bind(d["id"], "m2")
        self.assertEqual(c.exception.code, "DEPLOYMENT_IN_USE")
        locked = service.lock(d["id"], "m1")
        self.assertEqual(locked["status"], "LOCKED")
        self.assertIsNotNone(locked["locked_at"])
        with self.assertRaises(DeploymentError) as c:      # relocation rejected server-side
            service.update(d["id"], req(28.6, 77.2))
        self.assertEqual(c.exception.status, 409)
        self.assertEqual(service.get(d["id"])["origin"]["latitude"], 10.787)
        with self.assertRaises(DeploymentError):
            service.lock(d["id"], "other")

    def test_update_allowed_only_before_binding(self):
        d = service.create(req())
        self.assertAlmostEqual(service.update(d["id"], req(28.6139, 77.209))["origin"]["latitude"], 28.6139)
        service.bind(d["id"], "m9")
        with self.assertRaises(DeploymentError):
            service.update(d["id"], req(12.97, 77.59))

    def test_concurrent_approval_single_winner(self):
        d = service.create(req())
        results = []

        def go(i):
            try:
                service.bind(d["id"], f"mission{i}")
                results.append("ok")
            except DeploymentError as e:
                results.append(e.code)
        ts = [threading.Thread(target=go, args=(i,)) for i in range(20)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("DEPLOYMENT_IN_USE"), 19)

    def test_mission_cannot_have_two_deployments(self):
        a, b = service.create(req()), service.create(req(28.6139, 77.209))
        service.bind(a["id"], "m1")
        with self.assertRaises(DeploymentError) as c:
            service.bind(b["id"], "m1")
        self.assertEqual(c.exception.code, "MISSION_ALREADY_HAS_DEPLOYMENT")

    def test_legacy_and_history_and_persistence(self):
        self.assertTrue(service.for_mission("old-mission")["legacy"])
        d = service.create(req())
        service.bind(d["id"], "m1")
        service.set_store(Store(os.path.join(self.tmp, "d.db")))   # simulates backend restart
        got = service.for_mission("m1")
        self.assertFalse(got["legacy"])
        self.assertEqual(got["deployment"]["origin"]["longitude"], 79.1378)
        self.assertEqual(len(service.get_store().list()), 1)

    def test_not_found(self):
        with self.assertRaises(DeploymentError) as c:
            service.get("nope")
        self.assertEqual(c.exception.status, 404)


class Http(Base):
    def test_routes_if_httpx_available(self):
        try:
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
        except Exception:
            self.skipTest("httpx/TestClient not installed")
        from backend.app.deployment.router import router
        app = FastAPI()
        app.include_router(router)
        cl = TestClient(app)
        self.assertEqual(cl.get("/api/deployments/config").json()["default_selection"], None)
        r = cl.post("/api/deployments", json={"name": "t", "origin": {"latitude": 10.787, "longitude": 79.1378}, "confirmed": True})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(cl.post("/api/deployments", json={"name": "t", "origin": {"latitude": 47.0, "longitude": 8.5}, "confirmed": True}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
