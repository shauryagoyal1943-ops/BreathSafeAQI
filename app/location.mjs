export function stationCoordinates(station) {
  if (station?.latitude == null || station?.longitude == null || station.latitude === "" || station.longitude === "") {
    return null;
  }
  const lat = Number(station.latitude);
  const lon = Number(station.longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) {
    return null;
  }
  return { lat, lon };
}

export function distanceKm(a, b) {
  const radians = (degrees) => degrees * Math.PI / 180;
  const dLat = radians(b.lat - a.lat);
  const dLon = radians(b.lon - a.lon);
  const part = Math.sin(dLat / 2) ** 2
    + Math.cos(radians(a.lat)) * Math.cos(radians(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(part), Math.sqrt(1 - part));
}

export function nearestStation(stations, position) {
  return stations
    .map((station) => ({ station, coords: stationCoordinates(station) }))
    .filter((item) => item.coords)
    .map((item) => ({ ...item, distanceKm: distanceKm(position, item.coords) }))
    .sort((a, b) => a.distanceKm - b.distanceKm)[0] || null;
}

