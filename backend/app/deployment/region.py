"""Supported-region check (India).

Uses data/geo/india_boundary.geojson (Polygon / MultiPolygon, Feature or
FeatureCollection, lon/lat) when present. Otherwise falls back to a COARSE
hand-simplified outline that is NOT an authoritative national boundary: it can
admit points within roughly 30 km of the border or coast and is reported as
region_source = "approximate_outline". Drop an official GeoJSON in place to
replace it; no code change is needed.
"""
import json
import os
from pathlib import Path

from .geo import point_in_polygon

ROOT = Path(__file__).resolve().parents[3]
GEOJSON_PATH = Path(os.environ.get("SWARMSIM_INDIA_GEOJSON", ROOT / "data" / "geo" / "india_boundary.geojson"))

# (lon, lat) coarse mainland outline, coast pushed ~0.3 deg outward on purpose.
_MAINLAND = [
    (68.0, 23.7), (69.5, 24.3), (70.2, 25.7), (70.0, 27.0), (70.9, 28.0), (72.3, 28.9),
    (73.9, 29.9), (74.6, 31.0), (75.4, 32.3), (74.0, 33.8), (73.0, 34.7), (72.6, 36.0),
    (73.8, 37.1), (75.5, 37.1), (77.8, 35.6), (78.9, 34.4), (78.7, 33.0), (79.4, 32.6),
    (79.0, 31.2), (80.2, 30.6), (81.0, 30.2), (80.1, 28.8), (81.0, 28.4), (83.0, 27.4),
    (84.1, 27.3), (84.7, 27.0), (87.0, 26.5), (88.1, 26.4), (88.0, 27.5), (88.9, 28.1),
    (89.0, 27.3), (89.1, 26.85), (92.0, 26.85), (92.1, 27.9), (93.5, 28.6), (94.8, 29.4),
    (96.2, 29.5), (97.5, 28.3), (96.0, 27.3), (97.2, 27.1), (95.9, 26.1), (95.2, 26.6),
    (94.5, 25.2), (94.6, 24.0), (93.5, 22.9), (93.2, 22.1), (92.6, 22.0), (92.3, 23.0),
    (92.1, 24.0), (92.3, 24.9), (91.0, 25.15), (89.9, 25.25), (89.8, 25.9), (88.9, 26.0),
    (88.5, 25.0), (88.3, 24.5), (88.6, 24.0), (88.8, 23.3), (89.0, 22.3), (89.1, 21.5),
    (87.6, 21.3), (87.1, 20.9), (86.9, 20.0), (85.2, 19.2), (83.2, 17.4), (82.3, 16.5),
    (81.0, 15.6), (80.8, 13.8), (80.7, 12.8), (80.2, 11.6), (80.1, 10.3), (79.6, 9.2),
    (78.5, 8.6), (77.8, 7.7), (77.2, 7.9), (76.5, 8.8), (75.9, 10.8), (75.2, 12.2),
    (74.4, 13.8), (73.9, 15.1), (73.2, 16.8), (72.4, 18.9), (72.4, 20.7), (72.9, 21.7),
    (72.1, 21.1), (70.8, 20.6), (69.0, 21.9), (68.8, 22.9),
]
_ANDAMAN_NICOBAR = [(92.0, 6.5), (94.2, 6.5), (94.2, 14.0), (92.0, 14.0)]
_LAKSHADWEEP = [(71.8, 8.0), (74.0, 8.0), (74.0, 12.5), (71.8, 12.5)]
_FALLBACK = [_MAINLAND, _ANDAMAN_NICOBAR, _LAKSHADWEEP]

_cache = {"mtime": None, "rings": None, "source": None}


def _rings_from_geojson(obj):
    t = obj.get("type")
    if t == "FeatureCollection":
        out = []
        for f in obj.get("features", []):
            out += _rings_from_geojson(f)
        return out
    if t == "Feature":
        return _rings_from_geojson(obj.get("geometry") or {})
    if t == "Polygon":
        return [[(float(x), float(y)) for x, y, *_ in obj["coordinates"][0]]]
    if t == "MultiPolygon":
        return [[(float(x), float(y)) for x, y, *_ in poly[0]] for poly in obj["coordinates"]]
    return []


def _load():
    try:
        mtime = GEOJSON_PATH.stat().st_mtime
    except OSError:
        mtime = None
    if _cache["rings"] is not None and _cache["mtime"] == mtime:
        return _cache["rings"], _cache["source"]
    rings, source = _FALLBACK, "approximate_outline"
    if mtime is not None:
        try:
            parsed = _rings_from_geojson(json.loads(GEOJSON_PATH.read_text(encoding="utf-8")))
            if parsed:
                rings, source = parsed, "geojson:" + GEOJSON_PATH.name
        except (ValueError, KeyError, TypeError):
            pass  # unreadable dataset -> keep fallback, reported honestly
    _cache.update(mtime=mtime, rings=rings, source=source)
    return rings, source


def region_source():
    return _load()[1]


def in_supported_region(lat, lon):
    rings, source = _load()
    return any(point_in_polygon(lon, lat, r) for r in rings), source
