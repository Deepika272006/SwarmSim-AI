/* SwarmSim AI shared geo conversion. Mirrors backend/app/deployment/geo.py exactly.
   East/north are local simulation metres from the confirmed deployment origin.
   Terrain elevation and preview altitude are separate and never added here. */
(function (root) {
  "use strict";
  function metresPerDegree(latDeg) {
    var p = latDeg * Math.PI / 180;
    return {
      lat: 111132.92 - 559.82 * Math.cos(2 * p) + 1.175 * Math.cos(4 * p) - 0.0023 * Math.cos(6 * p),
      lon: 111412.84 * Math.cos(p) - 93.5 * Math.cos(3 * p) + 0.118 * Math.cos(5 * p)
    };
  }
  function check() {
    for (var i = 0; i < arguments.length; i++)
      if (typeof arguments[i] !== "number" || !isFinite(arguments[i])) throw new Error("non-finite coordinate");
  }
  function enuToGeodetic(originLat, originLon, east, north) {
    check(originLat, originLon, east, north);
    var m = metresPerDegree(originLat);
    return { latitude: originLat + north / m.lat, longitude: originLon + east / m.lon };
  }
  function geodeticToEnu(originLat, originLon, lat, lon) {
    check(originLat, originLon, lat, lon);
    var m = metresPerDegree(originLat);
    return { east: (lon - originLon) * m.lon, north: (lat - originLat) * m.lat };
  }
  root.SwarmGeo = { metresPerDegree: metresPerDegree, enuToGeodetic: enuToGeodetic, geodeticToEnu: geodeticToEnu };
})(typeof window !== "undefined" ? window : globalThis);
