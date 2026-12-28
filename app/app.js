import { distanceKm, nearestStation, stationCoordinates } from "./location.mjs";
import "./views.js";

const $ = (id) => document.getElementById(id);
const STORAGE_KEY = "breathsee.station_id";
const POLLUTANTS = {
  pm2_5: ["PM₂.₅", "µg/m³"], pm10: ["PM₁₀", "µg/m³"], no2: ["NO₂", "µg/m³"],
  o3: ["O₃", "µg/m³"], co: ["CO", "mg/m³"], so2: ["SO₂", "µg/m³"],
  nh3: ["NH₃", "µg/m³"], pb: ["Lead", "µg/m³"],
};
let stations = [];
let selectedStationId = localStorage.getItem(STORAGE_KEY);
let userPosition = null;
let installEvent = null;
let discoveryRetry = null;

function setConnection(message, isLive = false) {
  $("connection").innerHTML = `<i></i> ${message}`;
  $("connection").classList.toggle("live", isLive);
}

async function getJSON(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

function apiURL(path) {
  return new URL(`api/v1/${path}.json`, document.baseURI).toString();
}

function nameFor(station) {
  const city = String(station.city || "").trim();
  const state = String(station.state || "").trim();
  const raw = String(station.station || "").trim();
  const provider = raw.match(/(?:[-–—]\s*)(CPCB|DPCC|IITM)\s*$/i)?.[1]?.toUpperCase() || "CPCB";
  let label = raw.replace(/\s*[-–—]\s*(?:CPCB|DPCC|IITM)\s*$/i, "").trim();
  const places = [...new Map([city, state].filter(Boolean).map((place) => [place.toLocaleLowerCase(), place])).values()];
  for (const place of places) {
    if (place && !label.toLocaleLowerCase().includes(place.toLocaleLowerCase())) label += (label ? ", " : "") + place;
  }
  return label ? label + " (" + provider + ")" : provider + " station";
}
function formatDistance(km) {
  return km < 1 ? `${Math.round(km * 1000)} m away` : `${km.toFixed(km < 10 ? 1 : 0)} km away`;
}

function showNoReading(message, detail) {
  $("place").textContent = message;
  $("distance").textContent = detail;
  $("aqi").textContent = "—";
  $("gauge-value").textContent = "—";
  $("category").textContent = "No live AQI";
  $("advice").textContent = "BreathSee has no current station reading to show. Choose a station or use your location.";
  $("freshness").textContent = "Not a live reading";
  $("updated").textContent = "No recent update";
  $("preview").hidden = false;
  $("preview").textContent = "An AQI needs a selected station with enough recent CPCB readings. No sample value is shown.";
  $("pollutants").innerHTML = '<div class="empty">No recent pollutant readings.</div>';
  $("aqi-card").querySelector(".gauge").style.background = "conic-gradient(#91a59a 0 4%,#496c58 4%)";
}

function timeLabel(value) {
  if (!value) return "time unavailable";
  return new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function showPollutants(data) {
  const averages = data.averages || {};
  const latest = data.latest_observations || {};
  const indices = data.aqi?.sub_indices || {};
  const showingAverages = Object.keys(averages).length > 0;
  const readings = showingAverages ? averages : latest;
  const container = $("pollutants");
  container.replaceChildren();
  for (const [key, reading] of Object.entries(readings)) {
    const card = document.createElement("article");
    card.className = "pollutant";
    card.dataset.pollutant = key;
    const hasIndex = indices[key] != null || /AQI points/i.test(reading.unit || "");
    const stale = Boolean(data.stale) || !showingAverages;
    if (stale) card.classList.add("is-stale");
    const top = document.createElement("div");
    top.className = "pollutant-top";
    const pollutant = document.createElement("span");
    pollutant.textContent = POLLUTANTS[key]?.[0] || key.toUpperCase();
    const subIndex = document.createElement("span");
    subIndex.textContent = indices[key] == null ? (hasIndex ? "SUB-INDEX" : "AVERAGE") : `SUB-INDEX ${indices[key]}`;
    top.append(pollutant, subIndex);
    const value = document.createElement("div");
    value.className = "pollutant-value";
    value.textContent = `${Number(reading.value).toFixed(key === "co" && !hasIndex ? 2 : 1)} `;
    const unit = document.createElement("small");
    unit.textContent = reading.unit || POLLUTANTS[key]?.[1] || "";
    value.append(unit);
    const meter = document.createElement("div");
    meter.className = "pollutant-meter";
    meter.setAttribute("aria-label", hasIndex ? `AQI sub-index ${reading.value} out of 500` : "No comparable AQI sub-index");
    const meterFill = document.createElement("span");
    meterFill.style.width = hasIndex ? `${Math.max(0, Math.min(100, Number(reading.value) / 5))}%` : "0%";
    meter.append(meterFill);
    const status = document.createElement("div");
    status.className = "pollutant-status";
    status.textContent = stale
      ? `Last reported · ${timeLabel(reading.observed_at || data.coverage?.[key]?.last_update || data.last_update)}`
      : (indices[key] != null ? "CPCB-reported pollutant sub-index" : "Reported average");
    card.append(top, value, meter, status);
    container.append(card);
  }
  if (!container.childElementCount) container.innerHTML = '<div class="empty">No pollutant readings are available yet.</div>';
}

function paintAqi(data) {
  const calc = data.aqi || {};
  const value = calc.aqi;
  const station = data.station || {};
  $("place").textContent = nameFor(station) || "Station name unavailable";
  const stationCoords = stationCoordinates(station);
  const stationDistance = userPosition && stationCoords ? distanceKm(userPosition, stationCoords) : null;
  $("distance").textContent = stationDistance != null
    ? `CPCB monitor · ${formatDistance(stationDistance)} from you · neighborhood air may differ`
    : "CPCB monitoring station · neighborhood air may differ";
  $("aqi").textContent = value ?? "—";
  $("hero-number").textContent = value ?? "—";
  $("gauge-value").textContent = "";
  $("category").textContent = calc.category || "Insufficient data";
  $("hero-category").textContent = calc.category || "Overall AQI unavailable";
  const reported = data.latest_observations || {};
  const driverEntries = Object.entries(calc.sub_indices || {}).length ? Object.entries(calc.sub_indices || {}) : Object.entries(reported).map(([key, item]) => [key, item.value]);
  const driver = driverEntries.filter(([, score]) => Number.isFinite(Number(score))).sort((a, b) => Number(b[1]) - Number(a[1]))[0];
  $("hero-driver").textContent = driver
    ? `${Number.isFinite(value) ? "Dominant pollutant" : "Highest reported sub-index"} · ${POLLUTANTS[driver[0]]?.[0] || driver[0].toUpperCase()} · ${Number(driver[1]).toFixed(0)}`
    : "Dominant pollutant unavailable";
  $("hero-time").textContent = data.last_update ? `Last CPCB report · ${timeLabel(data.last_update)}` : "CPCB report time unavailable";
  const tone = {
    Good: ["#48875b", "#e7f3e6"], Satisfactory: ["#7c9a39", "#eef4dc"],
    Moderate: ["#b58524", "#fbf1d8"], Poor: ["#ce6c2b", "#fce8dc"],
    "Very Poor": ["#a84750", "#f6e2e4"], Severe: ["#82435d", "#f0e0e9"],
  }[calc.category] || ["#9a8a45", "#f5f0dc"];
  document.documentElement.style.setProperty("--aqi-accent", tone[0]);
  document.documentElement.style.setProperty("--aqi-tint", tone[1]);
  const guidance = {
    Good: "Air quality is good. Enjoy your usual outdoor activities.",
    Satisfactory: "Generally acceptable; sensitive people may experience minor breathing discomfort.",
    Moderate: "People with lung or heart conditions, children, and older adults should limit prolonged exertion.",
    Poor: "Reduce prolonged outdoor exertion, especially if you are sensitive to air pollution.",
    "Very Poor": "Avoid prolonged outdoor exertion. Follow local health advisories.",
    Severe: "Avoid outdoor exertion and follow local health advisories.",
  };
  const hasAqi = Number.isFinite(value);
  const subIndexCount = Object.keys(calc.sub_indices || {}).length;
  const latestCount = Object.keys(data.latest_observations || {}).length;
  $("advice").textContent = guidance[calc.category] || (hasAqi
    ? "AQI is calculated from eligible pollutant averages."
    : latestCount > 0
      ? "Recent pollutant sub-index readings are listed below, but there isn't enough 24-hour coverage for an overall AQI. At least 16 hourly readings for three eligible pollutants, including PM₁₀ or PM₂.₅, are needed."
      : subIndexCount > 0
        ? "Pollutant sub-indices are available, but the overall Indian AQI needs at least three eligible pollutants, including PM₁₀ or PM₂.₅."
        : "Waiting for recent CPCB pollutant readings.");
  $("freshness").textContent = data.stale ? "CPCB data may be delayed" : "CPCB data recent";
  $("updated").textContent = data.last_update
    ? `Station updated ${new Date(data.last_update).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}`
    : "Station update time unavailable";
  $("preview").hidden = true;
  showPollutants(data);
  const hue = value == null ? 145 : value <= 50 ? 112 : value <= 100 ? 75 : value <= 200 ? 48 : value <= 300 ? 25 : value <= 400 ? 8 : 345;
  const percent = Math.min(100, (value || 0) / 5);
  $("aqi-card").querySelector(".gauge").style.background = `conic-gradient(hsl(${hue} 60% 68%) 0 ${percent}%,#496c58 ${percent}%)`;
}

function renderStations(filter = "") {
  const query = filter.trim().toLocaleLowerCase();
  const list = stations.filter((station) => nameFor(station).toLocaleLowerCase().includes(query));
  const container = $("station-list");
  container.replaceChildren();
  if (!list.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = stations.length ? "No matching stations" : "No CPCB stations have been synced yet.";
    container.append(empty);
    return;
  }
  for (const station of list) {
    const button = document.createElement("button");
    button.className = "station-option";
    button.type = "button";
    const title = document.createElement("span");
    title.textContent = station.station;
    const details = document.createElement("small");
    const stationCoords = stationCoordinates(station);
    const distance = userPosition && stationCoords ? ` · ${formatDistance(distanceKm(userPosition, stationCoords))}` : "";
    details.textContent = `${station.city}, ${station.state}${distance}`;
    button.append(title, details);
    button.addEventListener("click", () => selectStation(station.station_id));
    container.append(button);
  }
}

async function selectStation(stationId) {
  selectedStationId = stationId;
  localStorage.setItem(STORAGE_KEY, stationId);
  $("station-picker").hidden = true;
  await loadStation(stationId);
}

async function loadStation(stationId) {
  setConnection("Loading station");
  try {
    const data = await getJSON(apiURL(`stations/${encodeURIComponent(stationId)}/aqi`));
    paintAqi(data);
    setConnection(data.stale ? "CPCB feed · delayed" : "CPCB feed", !data.stale);
    if (discoveryRetry) {
      window.clearTimeout(discoveryRetry);
      discoveryRetry = null;
    }
  } catch {
    showNoReading("Station data unavailable", "The local AQI service could not load this station.");
    setConnection("Service unavailable");
    scheduleDiscoveryRetry();
  }
}

async function useMyLocation() {
  if (!navigator.geolocation) {
    $("distance").textContent = "This browser does not provide location. Search for your station instead.";
    return;
  }
  const button = $("locate");
  button.disabled = true;
  button.textContent = "Finding nearest station…";
  navigator.geolocation.getCurrentPosition(async (position) => {
    userPosition = { lat: position.coords.latitude, lon: position.coords.longitude };
    const nearest = nearestStation(stations, userPosition);
    button.disabled = false;
    button.textContent = "◎ Use my location";
    renderStations($("station-search").value);
    if (!nearest) {
      $("distance").textContent = "Station coordinates are unavailable. Search and choose the closest known station.";
      return;
    }
    await selectStation(nearest.station.station_id);
  }, (error) => {
    button.disabled = false;
    button.textContent = "◎ Use my location";
    const messages = {
      1: "Location permission was declined. Search and choose a station manually.",
      2: "Your location is unavailable. Search and choose a station manually.",
      3: "Location lookup timed out. Try again or choose a station manually.",
    };
    $("distance").textContent = messages[error.code] || "Could not get your location. Choose a station manually.";
  }, { enableHighAccuracy: false, maximumAge: 300000, timeout: 12000 });
}

async function load() {
  setConnection("Refreshing");
  try {
    const result = await getJSON(apiURL("stations"));
    stations = result.stations || [];
    renderStations($("station-search").value);
    if (stations.length && discoveryRetry) {
      window.clearTimeout(discoveryRetry);
      discoveryRetry = null;
    }
    if (!stations.length) {
      selectedStationId = null;
      showNoReading("No station data synced", "Sync the CPCB feed, then choose a station or use your location.");
      setConnection("No live data");
      scheduleDiscoveryRetry();
      return;
    }
    if (selectedStationId && stations.some((station) => station.station_id === selectedStationId)) {
      await loadStation(selectedStationId);
    } else {
      selectedStationId = null;
      showNoReading("Choose your nearby station", "Use location for the closest listed station, or search manually.");
      setConnection("CPCB stations ready");
    }
  } catch {
    showNoReading("AQI service unavailable", "Start the BreathSee service and refresh this page.");
    setConnection("Service unavailable");
    scheduleDiscoveryRetry();
  }
}

function scheduleDiscoveryRetry() {
  if (discoveryRetry) return;
  discoveryRetry = window.setTimeout(() => {
    discoveryRetry = null;
    if (selectedStationId && stations.some((station) => station.station_id === selectedStationId)) {
      loadStation(selectedStationId);
    } else {
      load();
    }
  }, 15000);
}

async function showTrends() {
  if (!selectedStationId) {
    $("pollutants").innerHTML = '<div class="empty">Choose a station before viewing its history.</div>';
    return;
  }
  try {
    const result = await getJSON(apiURL(`stations/${encodeURIComponent(selectedStationId)}/history`));
    const values = (result.readings || []).filter((reading) => reading.pollutant === "pm2_5").slice(0, 200).reverse();
    if (!values.length) {
      $("pollutants").innerHTML = '<div class="empty">PM₂.₅ history is not available yet.</div>';
      return;
    }
    const min = Math.min(...values.map((reading) => reading.value));
    const max = Math.max(...values.map((reading) => reading.value));
    const span = max - min || 1;
    const points = values.map((reading, i) => `${i / Math.max(1, values.length - 1) * 300},${105 - (reading.value - min) / span * 85}`).join(" ");
    $("pollutants").innerHTML = `<section class="trend-card"><h3>PM₂.₅ history</h3><p>Stored station readings · ${values.length} points</p><svg class="chart" viewBox="0 0 300 120" role="img" aria-label="Recent PM2.5 readings chart"><path class="grid" d="M0 20H300 M0 60H300 M0 100H300"/><polyline points="${points}"/></svg><p>Range ${min.toFixed(1)}–${max.toFixed(1)} µg/m³</p></section>`;
  } catch {
    $("pollutants").innerHTML = '<div class="empty">Station history could not be loaded.</div>';
  }
}

$("locate").addEventListener("click", useMyLocation);
$("choose").addEventListener("click", () => {
  $("station-picker").hidden = !$("station-picker").hidden;
  renderStations($("station-search").value);
  if (!$("station-picker").hidden) $("station-search").focus();
});
$("station-search").addEventListener("input", (event) => renderStations(event.target.value));
$("refresh").addEventListener("click", load);
document.querySelectorAll(".nav-item").forEach((button) => button.addEventListener("click", async () => {
  document.querySelectorAll(".nav-item").forEach((item) => item.classList.toggle("active", item === button));
  $("station-picker").hidden = button.dataset.view !== "stations";
  if (button.dataset.view === "stations") {
    renderStations($("station-search").value);
    $("place").textContent = "Available CPCB stations";
  } else if (button.dataset.view === "trends") {
    await showTrends();
  } else {
    await load();
  }
  window.breathseeSetPanel?.(button.dataset.view);
}));
$("aqi-card").addEventListener("click", (event) => {
  if (!event.target.closest("button")) $("info").showModal();
});
$("close-info").addEventListener("click", () => $("info").close());
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installEvent = event;
  $("install").hidden = false;
});
$("install").addEventListener("click", async () => {
  if (!installEvent) return;
  installEvent.prompt();
  await installEvent.userChoice;
  installEvent = null;
  $("install").hidden = true;
});
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("./sw.js").catch(() => {}));
}
window.breathseeSelectStation = selectStation;
window.breathseeLoad = load;
load();
window.setInterval(() => {
  if (selectedStationId) loadStation(selectedStationId);
}, 15 * 60 * 1000);

