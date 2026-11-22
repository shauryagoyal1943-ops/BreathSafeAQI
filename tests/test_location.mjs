import assert from "node:assert/strict";
import { distanceKm, nearestStation, stationCoordinates } from "../app/location.mjs";

assert.equal(stationCoordinates({ latitude: null, longitude: 77 }), null);
assert.equal(stationCoordinates({ latitude: "NA", longitude: 77 }), null);
assert.ok(Math.abs(distanceKm({ lat: 28.6139, lon: 77.209 }, { lat: 28.6139, lon: 77.209 })) < 0.000001);

const result = nearestStation([
  { station_id: "far", latitude: 28.7, longitude: 77.4 },
  { station_id: "near", latitude: 28.62, longitude: 77.21 },
  { station_id: "invalid", latitude: "NA", longitude: 77 },
], { lat: 28.6139, lon: 77.209 });
assert.equal(result.station.station_id, "near");
assert.ok(result.distanceKm > 0 && result.distanceKm < 2);
assert.equal(nearestStation([{ latitude: null, longitude: null }], { lat: 0, lon: 0 }), null);
console.log("Nearest-station location checks passed.");

