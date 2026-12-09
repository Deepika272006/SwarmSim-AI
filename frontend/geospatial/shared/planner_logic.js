/* Pure, testable logic for the deployment planner (no DOM). Needs SwarmGeo (geo.js). */
(function (root) {
  "use strict";
  var LIMITS = { minArea: 100, maxArea: 25e6, minSide: 10, maxSide: 5000, minRadius: 10, maxRadius: 2820 };

  function parseCoord(text, min, max) {
    if (typeof text !== "string") return null;
    var t = text.trim();
    if (!/^[-+]?(\d+(\.\d*)?|\.\d+)$/.test(t)) return null;
    var v = Number(t);
    return isFinite(v) && v >= min && v <= max ? v : null;
  }
  function G() { return root.SwarmGeo; }

  function rectCorners(lat, lon, w, h) {
    var hw = w / 2, hh = h / 2, out = [];
    [[hw, hh], [hw, -hh], [-hw, -hh], [-hw, hh]].forEach(function (d) {
      var p = G().enuToGeodetic(lat, lon, d[0], d[1]);
      out.push([p.latitude, p.longitude]);
    });
    return out;
  }
  function polygonAreaM2(vertices, oLat, oLon) {
    var pts = vertices.map(function (v) { var e = G().geodeticToEnu(oLat, oLon, v.latitude, v.longitude); return [e.east, e.north]; });
    var s = 0;
    for (var i = 0; i < pts.length; i++) { var a = pts[i], b = pts[(i + 1) % pts.length]; s += a[0] * b[1] - b[0] * a[1]; }
    return Math.abs(s) / 2;
  }
  function boundaryAreaM2(area, origin) {
    if (!area || area.type === "none") return null;
    if (area.type === "circle") return Math.PI * area.radius * area.radius;
    if (area.type === "rectangle") return area.width * area.height;
    if (area.type === "polygon" && area.vertices.length >= 3) return polygonAreaM2(area.vertices, origin.latitude, origin.longitude);
    return null;
  }
  /* Returns an error string or null. */
  function validateArea(area) {
    if (!area || area.type === "none") return null;
    if (area.type === "circle") {
      if (!(area.radius >= LIMITS.minRadius && area.radius <= LIMITS.maxRadius)) return "Circle radius must be 10 to 2820 m.";
    } else if (area.type === "rectangle") {
      if (!(area.width >= LIMITS.minSide && area.width <= LIMITS.maxSide && area.height >= LIMITS.minSide && area.height <= LIMITS.maxSide))
        return "Rectangle sides must be 10 to 5000 m.";
    } else if (area.type === "polygon") {
      if (area.vertices.length < 3) return "Polygon needs at least 3 vertices.";
      if (area.vertices.length > 100) return "Polygon is limited to 100 vertices.";
    }
    return null;
  }
  function buildBoundary(area, origin) {
    if (!area || area.type === "none") return null;
    var c = area.center || origin;
    if (area.type === "circle") return { type: "circle", center: { latitude: c.latitude, longitude: c.longitude }, radius_m: area.radius };
    if (area.type === "rectangle") return { type: "rectangle", center: { latitude: c.latitude, longitude: c.longitude }, width_m: area.width, height_m: area.height };
    return { type: "polygon", vertices: area.vertices.map(function (v) { return { latitude: v.latitude, longitude: v.longitude }; }) };
  }
  var MESSAGES = {
    CONFIRMATION_REQUIRED: "Please confirm the deployment before continuing.",
    ORIGIN_REQUIRED: "Choose a deployment location first.",
    OUTSIDE_SUPPORTED_REGION: "That location is outside the supported India region.",
    OUTSIDE_HYBRID_REFERENCE: "That point is too far from the fixed hybrid simulation reference.",
    HYBRID_ORIGIN_FIXED: "Hybrid mode keeps its original PX4 simulation origin and cannot be relocated.",
    INVALID_BOUNDARY: "The mission area is not valid (size limits or crossing edges).",
    ORIGIN_OUTSIDE_BOUNDARY: "The deployment origin must lie inside the mission area.",
    DEPLOYMENT_LOCKED: "This deployment is already in use. Start a new deployment to change the location.",
    DEPLOYMENT_IN_USE: "This deployment already belongs to another mission.",
    DEMO_NOT_LAUNCHABLE: "Illustrative demo deployments cannot launch a mission.",
    NOT_FOUND: "That deployment no longer exists on the server."
  };
  function friendlyError(status, body) {
    if (body && body.error && MESSAGES[body.error]) return MESSAGES[body.error];
    if (body && body.detail && typeof body.detail === "string") return body.detail;
    if (Array.isArray(body && body.detail)) return "Some fields are invalid. Check coordinates and sizes.";
    return "Request failed (HTTP " + status + ").";
  }
  var api = { LIMITS: LIMITS, parseCoord: parseCoord, rectCorners: rectCorners, polygonAreaM2: polygonAreaM2,
              boundaryAreaM2: boundaryAreaM2, validateArea: validateArea, buildBoundary: buildBoundary, friendlyError: friendlyError };
  root.PlannerLogic = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
