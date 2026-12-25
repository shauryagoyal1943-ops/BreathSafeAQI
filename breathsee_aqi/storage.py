"""SQLite persistence for station metadata and hourly provider observations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from typing import Iterable

from .calculator import POLLUTANTS, calculate_aqi


def _utc(value: str | datetime) -> datetime:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        parsed = value
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if value else None


class AQIStore:
    """Small connection-per-operation SQLite store, suitable for the prototype."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS stations (
                    station_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    city TEXT NOT NULL,
                    station TEXT NOT NULL,
                    latitude REAL,
                    longitude REAL
                );
                CREATE TABLE IF NOT EXISTS observations (
                    station_id TEXT NOT NULL REFERENCES stations(station_id),
                    pollutant TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    source_unit TEXT,
                    unit_assumed INTEGER NOT NULL DEFAULT 0,
                    minimum REAL,
                    maximum REAL,
                    source TEXT NOT NULL,
                    PRIMARY KEY (station_id, pollutant, observed_at)
                );
                CREATE INDEX IF NOT EXISTS observations_recent
                    ON observations(station_id, observed_at DESC);
            """)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def _db(self):
        db = self._connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def upsert_records(self, records: Iterable[dict]) -> int:
        count = 0
        with self._db() as db:
            for item in records:
                db.execute("""
                    INSERT INTO stations (station_id, state, city, station, latitude, longitude)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(station_id) DO UPDATE SET
                        state=excluded.state, city=excluded.city, station=excluded.station,
                        latitude=COALESCE(excluded.latitude, stations.latitude),
                        longitude=COALESCE(excluded.longitude, stations.longitude)
                """, (item["station_id"], item["state"], item["city"], item["station"], item.get("latitude"), item.get("longitude")))
                db.execute("""
                    INSERT INTO observations (
                        station_id, pollutant, observed_at, value, unit, source_unit,
                        unit_assumed, minimum, maximum, source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(station_id, pollutant, observed_at) DO UPDATE SET
                        value=excluded.value, unit=excluded.unit, source_unit=excluded.source_unit,
                        unit_assumed=excluded.unit_assumed, minimum=excluded.minimum,
                        maximum=excluded.maximum, source=excluded.source
                """, (
                    item["station_id"], item["pollutant"], _iso(_utc(item["observed_at"])),
                    item["value"], item["unit"], item.get("source_unit"), int(item.get("unit_assumed", False)),
                    item.get("minimum"), item.get("maximum"), item.get("source", "unknown"),
                ))
                count += 1
        return count

    def list_stations(self) -> list[dict]:
        with self._db() as db:
            rows = db.execute("""
                SELECT s.*, MAX(o.observed_at) AS last_update
                FROM stations s LEFT JOIN observations o USING (station_id)
                GROUP BY s.station_id ORDER BY s.state, s.city, s.station
            """).fetchall()
        return [dict(row) for row in rows]

    def has_station(self, station_id: str) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM stations WHERE station_id=?", (station_id,)).fetchone() is not None

    def history(self, station_id: str, limit: int = 48) -> list[dict]:
        limit = max(1, min(1000, limit))
        with self._db() as db:
            rows = db.execute("""
                SELECT pollutant, observed_at, value, unit, source_unit, unit_assumed,
                       minimum, maximum, source
                FROM observations WHERE station_id=?
                ORDER BY observed_at DESC, pollutant LIMIT ?
            """, (station_id, limit)).fetchall()
        return [dict(row) for row in rows]

    def station_aqi(self, station_id: str, *, now: datetime | None = None) -> dict | None:
        as_of = _utc(now) if now else datetime.now(timezone.utc)
        day_start = as_of - timedelta(hours=24)
        with self._db() as db:
            station = db.execute("SELECT * FROM stations WHERE station_id=?", (station_id,)).fetchone()
            if station is None:
                return None
            rows = db.execute("""
                SELECT * FROM observations
                WHERE station_id=?
            """, (station_id,)).fetchall()

        parsed = []
        for row in rows:
            observed = _utc(row["observed_at"])
            if day_start < observed <= as_of:
                parsed.append((dict(row), observed))
        recent = parsed
        averages: dict[str, float] = {}
        valid_hours: dict[str, int] = {}
        coverage: dict[str, dict] = {}
        latest_observations: dict[str, dict] = {}
        for row, observed in recent:
            pollutant = row["pollutant"]
            previous = latest_observations.get(pollutant)
            if previous is None or observed > previous["_observed"]:
                latest_observations[pollutant] = {
                    "value": row["value"],
                    "unit": row["unit"],
                    "observed_at": _iso(observed),
                    "_observed": observed,
                }
        for pollutant, definition in POLLUTANTS.items():
            pollutant_rows = [(row, observed) for row, observed in recent if row["pollutant"] == pollutant]
            hourly_samples: dict[datetime, list[float]] = {}
            for row, observed in pollutant_rows:
                hour = observed.replace(minute=0, second=0, microsecond=0)
                hourly_samples.setdefault(hour, []).append(float(row["value"]))
            hourly_averages = {
                hour: sum(values) / len(values)
                for hour, values in hourly_samples.items()
            }
            valid_hours[pollutant] = len(hourly_averages)

            if definition.averaging_hours == 24:
                selected_hours = hourly_averages
                eligible = len(hourly_averages) >= 16
            else:
                start_8h = as_of - timedelta(hours=8)
                selected_hours = {
                    hour: value for hour, value in hourly_averages.items()
                    if start_8h < hour <= as_of
                }
                eligible = len(hourly_averages) >= 16 and len(selected_hours) == 8

            coverage[pollutant] = {
                "valid_hourly_readings": len(selected_hours),
                "required_hourly_readings": 16 if definition.averaging_hours == 24 else 8,
                "covered_hours_24h": len(hourly_averages),
                "eligible": eligible,
                "last_update": _iso(max((observed for _, observed in pollutant_rows), default=None)),
            }
            if eligible and selected_hours:
                averages[pollutant] = sum(selected_hours.values()) / len(selected_hours)

        calculation = calculate_aqi(averages, valid_hours=valid_hours)
        latest = max((observed for _, observed in recent), default=None)
        return {
            "station": dict(station),
            "as_of": _iso(as_of),
            "last_update": _iso(latest),
            "stale": latest is None or as_of - latest > timedelta(hours=1),
            "averages": {
                key: {"value": round(value, 6), "unit": POLLUTANTS[key].unit,
                      "averaging_hours": POLLUTANTS[key].averaging_hours}
                for key, value in averages.items()
            },
            "latest_observations": {
                key: {field: value for field, value in item.items() if field != "_observed"}
                for key, item in latest_observations.items()
            },
            "coverage": coverage,
            "aqi": calculation.as_dict(),
        }

