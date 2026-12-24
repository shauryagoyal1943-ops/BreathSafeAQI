"""Archive hourly Delhi station snapshots for verification and CSV download."""
import argparse
import csv
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sqlite3

from .storage import AQIStore

IST = timezone(timedelta(hours=5, minutes=30))
POLLUTANTS = ("pm2_5", "pm10", "no2", "so2", "co", "o3", "nh3", "pb")
FIELDS = ["snapshot_utc", "snapshot_ist", "station_id", "station", "city",
          "source_last_update", "stale", "aqi", "category", "status",
          "eligible_pollutants"] + [p + suffix for p in POLLUTANTS
          for suffix in ("_latest", "_unit", "_observed_at", "_average", "_subindex")]


def capture(store, now=None):
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    # One snapshot per station per hour, even when a workflow is retried.
    hour = now.replace(minute=0, second=0, microsecond=0).isoformat()
    with store._db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS delhi_snapshots (
            hour TEXT NOT NULL, station_id TEXT NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(hour, station_id))""")
    stations = [s for s in store.list_stations()
                if s["state"].strip().casefold() in {"delhi", "nct of delhi"}]
    rows = []
    for station in stations:
        result = store.station_aqi(station["station_id"], now=now)
        calc = result["aqi"]
        row = dict(snapshot_utc=now.isoformat(), snapshot_ist=now.astimezone(IST).isoformat(),
                   station_id=station["station_id"], station=station["station"],
                   city=station["city"], source_last_update=result["last_update"],
                   stale=result["stale"], aqi=calc["aqi"], category=calc["category"],
                   status=calc["status"], eligible_pollutants="|".join(calc["eligible_pollutants"]))
        for p in POLLUTANTS:
            latest = result["latest_observations"].get(p, {})
            row.update({p+"_latest": latest.get("value"), p+"_unit": latest.get("unit"),
                        p+"_observed_at": latest.get("observed_at"),
                        p+"_average": result["averages"].get(p, {}).get("value"),
                        p+"_subindex": calc["sub_indices"].get(p)})
        rows.append((hour, station["station_id"], json.dumps(row, ensure_ascii=False)))
    with store._db() as db:
        db.executemany("INSERT INTO delhi_snapshots VALUES (?, ?, ?) ON CONFLICT(hour, station_id) DO UPDATE SET payload=excluded.payload", rows)
    return len(rows)


def export(store, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with store._db() as db:
        rows = db.execute("SELECT payload FROM delhi_snapshots ORDER BY hour, station_id").fetchall()
    files = {}
    for item in rows:
        row = json.loads(item["payload"])
        date = row["snapshot_ist"][:10]
        files.setdefault(date, []).append(row)
    for date, records in files.items():
        with (directory / (date + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(records)
    links = "".join(f'<li><a href="{date}.csv">{date} CSV</a> ({len(files[date])} records)</li>'
                    for date in sorted(files, reverse=True))
    (directory / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>Delhi hourly records</title><h1>Delhi hourly station records</h1>'
        '<p>Times are shown in IST and UTC. Each row is a collected snapshot. Blank AQI means '
        'insufficient data. Source timestamps may repeat. Concentrations use the unit in each column group.</p>'
        '<p><a href="../">Back to BreathSee</a></p><ul>' + links + '</ul>', encoding="utf-8")
    return len(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    store = AQIStore(args.db)
    print(json.dumps({"captured": capture(store), "archived": export(store, args.output)}))


if __name__ == "__main__":
    main()
