const main = document.querySelector("main");
const airSections = [...main.children];
const selectedKey = "breathsee.station_id";
const names = { pm2_5: "PM₂.₅", pm10: "PM₁₀", no2: "NO₂", o3: "O₃", co: "CO", so2: "SO₂", nh3: "NH₃", pb: "Lead" };
let stations = [];
let historyCache = null;
let loadedHistoryFor = "";

const panels = document.createElement("section");
panels.id = "stations-panel";
panels.hidden = true;
panels.innerHTML = '<header class="view-header"><span class="eyebrow">CPCB MONITOR DIRECTORY</span><h1>Stations by state</h1><p>Browse CPCB monitoring stations across India.</p><label class="view-search"><span>Search stations</span><input type="search" id="directory-search" placeholder="Search a station, city, or state"></label><div class="view-summary" id="directory-summary"></div></header><div class="state-groups" id="state-groups"></div>';
main.append(panels);

const trendPanel = document.createElement("section");
trendPanel.id = "trends-panel";
trendPanel.hidden = true;
trendPanel.innerHTML = '<header class="view-header"><span class="eyebrow">DAILY HISTORY · CPCB FEED</span><h1>Pollutant trends</h1><p>Hourly reported pollutant sub-indices for one station and day.</p><div class="trend-controls"><label>Station<select id="trend-station"></select></label><label>Day<input id="trend-date" type="date"></label></div></header><div id="trend-results" class="trend-results"><div class="trend-empty">Choose a station to view its daily pollutant trends.</div></div>';
main.append(trendPanel);

const viewStyle = document.createElement("style");
viewStyle.textContent = "main > [hidden]{display:none!important}.view-header{padding:22px 22px 16px}.view-header h1{font-size:28px;letter-spacing:-.8px;margin:8px 0 5px;color:#183c30}.view-header p{font-size:13px;line-height:1.5;color:#78877f;margin:0 0 15px}.view-search{display:grid;gap:6px;font-size:11px;font-weight:700;color:#547161}.view-search input,.trend-controls select,.trend-controls input{width:100%;min-width:0;padding:11px 12px;border:1px solid #dce7db;border-radius:11px;background:#fbfcfa;color:#244e3d;font:inherit}.view-summary{margin-top:10px;color:#7d8e83;font-size:11px}.state-groups{padding:0 18px 18px;display:grid;gap:8px}.state-group{overflow:hidden;border:1px solid #dce7db;border-radius:14px;background:#fbfcfa}.state-group summary{padding:14px 15px;display:flex;align-items:center;justify-content:space-between;gap:12px;list-style:none;cursor:pointer;color:#244e3d;font-weight:750;font-size:13px}.state-group summary::-webkit-details-marker{display:none}.state-group summary:after{content:'＋';font-size:15px;color:#6c9279}.state-group[open] summary:after{content:'−'}.state-count{margin-left:auto;color:#87958c;font-weight:500;font-size:10px}.state-stations{border-top:1px solid #edf1ed;padding:2px 12px 8px}.directory-station{display:flex;width:100%;align-items:center;justify-content:space-between;gap:12px;padding:11px 3px;border:0;border-bottom:1px solid #edf1ed;background:none;text-align:left;color:#244e3d;font:inherit;cursor:pointer}.directory-station:last-child{border-bottom:0}.directory-station strong{display:block;font-size:12px}.directory-station small{display:block;margin-top:3px;color:#87958c;font-size:10px}.directory-station b{flex:none;color:#6c9279;font-size:10px}.directory-station.selected b{color:#3d7650}.trend-controls{display:grid;grid-template-columns:minmax(0,1fr) minmax(130px,.65fr);gap:10px}.trend-controls label{display:grid;gap:6px;color:#547161;font-size:11px;font-weight:700}.trend-results{display:grid;gap:9px;padding:0 18px 20px}.trend-day-note{margin:0 2px 3px;color:#7d8e83;font-size:11px}.trend-card{margin:0;padding:14px 15px}.trend-card-head{display:flex;justify-content:space-between;align-items:start;gap:10px}.trend-card h2{font-size:15px;margin:0;color:#244e3d}.trend-latest{text-align:right;font-size:13px;font-weight:750;color:#35664c;white-space:nowrap}.trend-latest small{display:block;margin-top:3px;font-size:9px;font-weight:500;color:#829087}.trend-chart{width:100%;height:108px;margin-top:10px;overflow:visible}.trend-chart polyline{fill:none;stroke:#60936b;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}.trend-chart circle{fill:#60936b}.trend-chart line{stroke:#edf1ed;stroke-width:1}.trend-range{display:flex;justify-content:space-between;gap:8px;color:#829087;font-size:9px}.trend-empty{padding:24px 16px;border:1px dashed #d9e4d9;border-radius:15px;color:#77887e;text-align:center;font-size:12px;line-height:1.5}@media(min-width:600px){.view-header{padding:28px 24px 18px}.view-header h1{font-size:32px}.state-groups{grid-template-columns:repeat(2,minmax(0,1fr));align-items:start}}@media(max-width:420px){.trend-controls{grid-template-columns:minmax(0,1fr) minmax(115px,.7fr)}.view-header{padding-top:18px}.view-header h1{font-size:25px}}";
document.head.append(viewStyle);

function dateKey(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
}
function timeLabel(value) {
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
function numberLabel(value) {
  return Number(value).toLocaleString([], { maximumFractionDigits: 1 });
}
function renderDirectory() {
  const query = document.getElementById("directory-search").value.trim().toLocaleLowerCase();
  const grouped = new Map();
  for (const station of stations) {
    const state = station.state || "State unavailable";
    if (query && ![station.station, station.city, station.state].join(" ").toLocaleLowerCase().includes(query)) continue;
    if (!grouped.has(state)) grouped.set(state, []);
    grouped.get(state).push(station);
  }
  const root = document.getElementById("state-groups");
  root.replaceChildren();
  const total = [...grouped.values()].reduce((sum, entries) => sum + entries.length, 0);
  document.getElementById("directory-summary").textContent = total.toLocaleString() + " stations · " + grouped.size + " states";
  if (!total) {
    const empty = document.createElement("div");
    empty.className = "trend-empty";
    empty.textContent = stations.length ? "No stations match your search." : "No CPCB stations are available right now.";
    root.append(empty);
    return;
  }
  [...grouped.entries()].sort((a, b) => a[0].localeCompare(b[0])).forEach(([state, entries], index) => {
    entries.sort((a, b) => (a.station || "").localeCompare(b.station || ""));
    const details = document.createElement("details");
    details.className = "state-group";
    details.open = Boolean(query) || index === 0;
    const summary = document.createElement("summary");
    const stateName = document.createElement("span");
    stateName.textContent = state;
    const count = document.createElement("span");
    count.className = "state-count";
    count.textContent = entries.length + (entries.length === 1 ? " station" : " stations");
    summary.append(stateName, count);
    const list = document.createElement("div");
    list.className = "state-stations";
    for (const station of entries) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "directory-station" + (station.station_id === localStorage.getItem(selectedKey) ? " selected" : "");
      const info = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = station.station || "Unnamed CPCB station";
      const city = document.createElement("small");
      city.textContent = station.city || state;
      info.append(title, city);
      const marker = document.createElement("b");
      marker.textContent = station.station_id === localStorage.getItem(selectedKey) ? "SELECTED" : "CPCB";
      button.append(info, marker);
      button.addEventListener("click", async () => {
        await window.breathseeSelectStation(station.station_id);
        renderDirectory();
        refreshTrendStationOptions();
      });
      list.append(button);
    }
    details.append(summary, list);
    root.append(details);
  });
}
function refreshTrendStationOptions() {
  const select = document.getElementById("trend-station");
  const previous = select.value || localStorage.getItem(selectedKey) || "";
  select.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = stations.length ? "Choose a station" : "No stations available";
  select.append(placeholder);
  stations.slice().sort((a, b) => ((a.state || "") + " " + (a.station || "")).localeCompare((b.state || "") + " " + (b.station || ""))).forEach((station) => {
    const option = document.createElement("option");
    option.value = station.station_id;
    option.textContent = (station.station || "Station") + " · " + (station.state || "India");
    select.append(option);
  });
  select.value = stations.some((station) => station.station_id === previous) ? previous : "";
}
function renderTrendCards(readings, day) {
  const root = document.getElementById("trend-results");
  root.replaceChildren();
  const byPollutant = new Map();
  for (const reading of readings) {
    if (dateKey(reading.observed_at) !== day || !Number.isFinite(Number(reading.value))) continue;
    if (!byPollutant.has(reading.pollutant)) byPollutant.set(reading.pollutant, []);
    byPollutant.get(reading.pollutant).push(reading);
  }
  const order = ["pm2_5", "pm10", "no2", "o3", "co", "so2", "nh3", "pb"];
  const keys = order.filter((key) => byPollutant.has(key));
  if (!keys.length) {
    const empty = document.createElement("div");
    empty.className = "trend-empty";
    empty.textContent = "No stored pollutant readings for this station on the selected day. Try another date.";
    root.append(empty);
    return;
  }
  const note = document.createElement("p");
  note.className = "trend-day-note";
  note.textContent = keys.length + " pollutants · CPCB-reported sub-index points";
  root.append(note);
  for (const key of keys) {
    const values = byPollutant.get(key).sort((a, b) => new Date(a.observed_at) - new Date(b.observed_at));
    const numeric = values.map((entry) => Number(entry.value));
    const min = Math.min(...numeric);
    const max = Math.max(...numeric);
    const span = max - min || 1;
    const card = document.createElement("article");
    card.className = "trend-card";
    const head = document.createElement("div");
    head.className = "trend-card-head";
    const title = document.createElement("h2");
    title.textContent = names[key] || key.toUpperCase();
    const last = values[values.length - 1];
    const latest = document.createElement("div");
    latest.className = "trend-latest";
    latest.append(document.createTextNode(numberLabel(last.value) + " " + (last.unit || "AQI points")));
    const latestTime = document.createElement("small");
    latestTime.textContent = "Latest · " + timeLabel(last.observed_at);
    latest.append(latestTime);
    head.append(title, latest);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 300 100");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", (names[key] || key) + " sub-index trend, " + values.length + " readings");
    svg.classList.add("trend-chart");
    [12, 50, 88].forEach((y) => {
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", "0"); line.setAttribute("x2", "300");
      line.setAttribute("y1", String(y)); line.setAttribute("y2", String(y));
      svg.append(line);
    });
    const coords = values.map((entry, index) => {
      const x = values.length === 1 ? 150 : index / (values.length - 1) * 300;
      const y = 88 - (Number(entry.value) - min) / span * 76;
      return x + "," + y;
    });
    const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    line.setAttribute("points", coords.join(" "));
    svg.append(line);
    if (values.length === 1) {
      const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("cx", "150"); dot.setAttribute("cy", "50"); dot.setAttribute("r", "4");
      svg.append(dot);
    }
    const range = document.createElement("div");
    range.className = "trend-range";
    const low = document.createElement("span");
    low.textContent = numberLabel(min) + " min · " + timeLabel(values[0].observed_at);
    const count = document.createElement("span");
    count.textContent = values.length + (values.length === 1 ? " reading" : " readings");
    const high = document.createElement("span");
    high.textContent = numberLabel(max) + " max · " + timeLabel(last.observed_at);
    range.append(low, count, high);
    card.append(head, svg, range);
    root.append(card);
  }
}
async function loadDailyTrends() {
  const stationId = document.getElementById("trend-station").value;
  const dateInput = document.getElementById("trend-date");
  const root = document.getElementById("trend-results");
  if (!stationId) {
    root.innerHTML = '<div class="trend-empty">Choose a station to view its daily pollutant trends.</div>';
    return;
  }
  try {
    if (loadedHistoryFor !== stationId || !historyCache) {
      root.innerHTML = '<div class="trend-empty">Loading the station’s hourly history…</div>';
      const url = new URL("api/v1/stations/" + encodeURIComponent(stationId) + "/history.json", document.baseURI);
      url.searchParams.set("limit", "1000");
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) throw new Error("History unavailable");
      const result = await response.json();
      historyCache = result.readings || [];
      loadedHistoryFor = stationId;
    }
    if (!historyCache.length) {
      root.innerHTML = '<div class="trend-empty">No stored hourly pollutant history is available for this station yet.</div>';
      return;
    }
    const days = historyCache.map((entry) => dateKey(entry.observed_at)).filter(Boolean).sort();
    const latestDay = days[days.length - 1];
    const earliestDay = days[0];
    dateInput.max = latestDay;
    dateInput.min = earliestDay;
    if (!dateInput.value || dateInput.value > latestDay || dateInput.value < earliestDay) dateInput.value = latestDay;
    renderTrendCards(historyCache, dateInput.value);
  } catch {
    root.innerHTML = '<div class="trend-empty">Station history could not be loaded. Refresh the app and try again.</div>';
  }
}
function setPanel(view) {
  for (const section of airSections) section.hidden = view !== "air";
  panels.hidden = view !== "stations";
  trendPanel.hidden = view !== "trends";
  if (view === "stations") renderDirectory();
  if (view === "trends") {
    refreshTrendStationOptions();
    loadDailyTrends();
  }
  window.scrollTo({ top: 0, behavior: "instant" });
}
window.breathseeSetPanel = setPanel;
document.getElementById("directory-search").addEventListener("input", renderDirectory);
document.getElementById("trend-station").addEventListener("change", async (event) => {
  historyCache = null;
  loadedHistoryFor = "";
  if (event.target.value) await window.breathseeSelectStation(event.target.value);
  await loadDailyTrends();
  renderDirectory();
});
document.getElementById("trend-date").addEventListener("change", () => {
  if (historyCache) renderTrendCards(historyCache, document.getElementById("trend-date").value);
});
document.querySelectorAll(".nav-item").forEach((button) => button.addEventListener("click", () => setPanel(button.dataset.view)));
const result = await fetch(new URL("api/v1/stations.json", document.baseURI), { cache: "no-store" }).then((response) => response.ok ? response.json() : { stations: [] }).catch(() => ({ stations: [] }));
stations = result.stations || [];
refreshTrendStationOptions();
