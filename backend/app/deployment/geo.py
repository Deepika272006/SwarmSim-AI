"""Shared geographic conversion for SwarmSim AI (single source of truth).

Local frame: east (m), north (m) relative to a deployment origin, plus
relative simulation altitude (m). Terrain elevation is NOT handled here and
must be added separately by the display layer.
Equirectangular local-tangent approximation using WGS84 series for metres
per degree; error is well under 0.1 percent for areas of a few kilometres.
frontend/geospatial/shared/geo.js implements the identical formulas.
"""
import math


def _finite(*values):
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("non-finite or non-numeric coordinate")


def metres_per_degree(lat_deg):
    p = math.radians(lat_deg)
    m_lat = 111132.92 - 559.82 * math.cos(2 * p) + 1.175 * math.cos(4 * p) - 0.0023 * math.cos(6 * p)
    m_lon = 111412.84 * math.cos(p) - 93.5 * math.cos(3 * p) + 0.118 * math.cos(5 * p)
    return m_lat, m_lon


def enu_to_geodetic(origin_lat, origin_lon, east, north):
    _finite(origin_lat, origin_lon, east, north)
    if not -90 < origin_lat < 90:
        raise ValueError("origin latitude out of range")
    m_lat, m_lon = metres_per_degree(origin_lat)
    return origin_lat + north / m_lat, origin_lon + east / m_lon


def geodetic_to_enu(origin_lat, origin_lon, lat, lon):
    _finite(origin_lat, origin_lon, lat, lon)
    if not -90 < origin_lat < 90:
        raise ValueError("origin latitude out of range")
    m_lat, m_lon = metres_per_degree(origin_lat)
    return (lon - origin_lon) * m_lon, (lat - origin_lat) * m_lat


def haversine_m(lat1, lon1, lat2, lon2):
    _finite(lat1, lon1, lat2, lon2)
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def polygon_area_m2(points_en):
    """Shoelace area of [(east, north), ...] in metres."""
    n = len(points_en)
    s = 0.0
    for i in range(n):
        x1, y1 = points_en[i]
        x2, y2 = points_en[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def point_in_polygon(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _ccw(a, b, c):
    return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_intersect(p1, p2, p3, p4):
    d1, d2 = _ccw(p3, p4, p1), _ccw(p3, p4, p2)
    d3, d4 = _ccw(p1, p2, p3), _ccw(p1, p2, p4)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 != 0 and d2 != 0 and d3 != 0 and d4 != 0


def polygon_is_simple(poly):
    n = len(poly)
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            if segments_intersect(a1, a2, poly[j], poly[(j + 1) % n]):
                return False
    return True
