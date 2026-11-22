"""CSV ingestion, validation, averaging, and AQI handoff for Phase 2.

Input rows are CPCB-style 15-minute average observations. Timestamps must be
ISO-8601 strings with an explicit UTC offset; the interval is [start, end].
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
from typing import Iterable

from .calculator import POLLUTANTS, calculate_aqi


_REQUIRED_COLUMNS = {
    "station_id", "pollutant", "start", "end", "value", "unit",
    "calibration_flag", "maintenance_flag",
}
_QUARTER = timedelta(minutes=15)
_MAX_FRESHNESS = timedelta(hours=1)
_POLLUTANT_ALIASES = {
    "PM10": "pm10", "PM2.5": "pm2_5", "PM25": "pm2_5", "PM2_5": "pm2_5",
    "NO2": "no2", "O3": "o3", "OZONE": "o3", "CO": "co", "SO2": "so2",
    "NH3": "nh3", "PB": "pb",
}


@dataclass(frozen=True)
class Reading:
    station_id: str
    pollutant: str
    start: datetime
    end: datetime
    value: float
    unit: str


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset, such as +05:30")
    return parsed


def _pollutant_key(value: str) -> str:
    compact = re.sub(r"\s+", "", value.strip().upper())
    if compact not in _POLLUTANT_ALIASES:
        raise ValueError(f"unsupported pollutant {value!r}")
    return _POLLUTANT_ALIASES[compact]


def normalize_concentration(pollutant: str, value: float, unit: str) -> tuple[float, str]:
    """Convert common CPCB/source units to the Phase 1 breakpoint unit.

    Gas ppb conversions use CPCB's transmission-protocol factors at 25°C.
    """
    if not math.isfinite(value) or value < 0:
        raise ValueError("value must be finite and non-negative")
    token = unit.strip().lower().replace("μ", "µ").replace("³", "3").replace(" ", "")
    token = token.replace("μg", "µg")
    canonical = POLLUTANTS[pollutant].unit
    if token in {"µg/m3", "ug/m3", "mcg/m3"}:
        if pollutant == "co":
            return value / 1000, canonical
        return value, canonical
    if token in {"mg/m3", "mgm-3"}:
        if pollutant == "co":
            return value, canonical
        if pollutant in {"pm10", "pm2_5"}:
            return value * 1000, canonical
        raise ValueError(f"{unit!r} is not a supported unit for {POLLUTANTS[pollutant].name}")
    if token in {"ppm"} and pollutant == "co":
        return value * 1.145, canonical
    if token == "ppb":
        factors = {"no2": 1.88, "so2": 2.62, "o3": 1.96, "nh3": 0.70}
        if pollutant in factors:
            return value * factors[pollutant], canonical
    raise ValueError(f"unsupported unit {unit!r} for {POLLUTANTS[pollutant].name}")


def _flagged(value: str, field: str) -> bool:
    flag = value.strip().lower()
    if flag in {"0", "false", "no"}:
        return False
    if flag in {"1", "true", "yes"}:
        return True
    raise ValueError(f"{field} must be 0 or 1")


def load_csv(path: str | Path) -> tuple[list[Reading], list[dict]]:
    """Read normalized CPCB-style CSV; return accepted rows and row issues."""
    readings: list[Reading] = []
    issues: list[dict] = []
    with Path(path).open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header")
        reader.fieldnames = [name.strip().lower() for name in reader.fieldnames]
        missing = _REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError("CSV is missing columns: " + ", ".join(sorted(missing)))

        seen: dict[tuple, int] = {}
        duplicate_rows: set[int] = set()
        parsed_rows: list[tuple[int, Reading]] = []
        for row_number, row in enumerate(reader, start=2):
            station_id = (row.get("station_id") or "").strip()
            pollutant_label = (row.get("pollutant") or "").strip()
            try:
                if not station_id:
                    raise ValueError("station_id cannot be empty")
                pollutant = _pollutant_key(pollutant_label)
                start = _parse_time(row["start"])
                end = _parse_time(row["end"])
                if end - start != _QUARTER:
                    raise ValueError("interval must be exactly 15 minutes")
                if any(moment.minute % 15 or moment.second or moment.microsecond for moment in (start, end)):
                    raise ValueError("interval boundaries must align to 00, 15, 30, or 45 minutes")
                calibration = _flagged(row["calibration_flag"], "calibration_flag")
                maintenance = _flagged(row["maintenance_flag"], "maintenance_flag")
                if calibration or maintenance:
                    raise ValueError("reading excluded by calibration or maintenance flag")
                raw_value = float(row["value"])
                value, unit = normalize_concentration(pollutant, raw_value, row["unit"])
                reading = Reading(station_id, pollutant, start, end, value, unit)
                key = (station_id, pollutant, start, end)
                if key in seen:
                    duplicate_rows.add(seen[key])
                    duplicate_rows.add(row_number)
                else:
                    seen[key] = row_number
                parsed_rows.append((row_number, reading))
            except (KeyError, TypeError, ValueError) as exc:
                issues.append({"row": row_number, "station_id": station_id, "pollutant": pollutant_label, "reason": str(exc)})

        for row_number, reading in parsed_rows:
            if row_number in duplicate_rows:
                issues.append({"row": row_number, "station_id": reading.station_id, "pollutant": reading.pollutant,
                               "reason": "duplicate interval; all copies excluded"})
            else:
                readings.append(reading)
    return readings, issues


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _hour_bucket(reading: Reading) -> datetime:
    midpoint = reading.start + (reading.end - reading.start) / 2
    return midpoint.replace(minute=0, second=0, microsecond=0)


def evaluate_station(
    station_id: str,
    readings: Iterable[Reading],
    *,
    as_of: datetime | None = None,
    row_issues: list[dict] | None = None,
) -> dict:
    """Average one station's readings and pass valid averages to Phase 1.

    For 24-hour pollutants, at least 64 valid quarter-hour values spanning at
    least 16 distinct hours are needed. For CO/O3, the 8-hour window must have
    all 32 quarter-hour intervals, and the pollutant must also have at least 16
    covered hours over the trailing 24 hours, following CPCB's stated minimum
    16-hour data rule.
    """
    station_readings = [r for r in readings if r.station_id == station_id]
    if as_of is None:
        if not station_readings:
            raise ValueError(f"no valid readings for station {station_id!r}")
        as_of_utc = max(r.end for r in station_readings).astimezone(timezone.utc)
    else:
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of must include a timezone offset")
        as_of_utc = as_of.astimezone(timezone.utc)

    trailing_24h_start = as_of_utc - timedelta(hours=24)
    trailing_24h = [r for r in station_readings if trailing_24h_start < r.end <= as_of_utc]
    last_reading = max((r.end for r in station_readings if r.end <= as_of_utc), default=None)
    valid_averages: dict[str, float] = {}
    valid_hours: dict[str, int] = {}
    coverage: dict[str, dict] = {}

    for pollutant, details in POLLUTANTS.items():
        day_rows = [r for r in trailing_24h if r.pollutant == pollutant]
        covered_hours_24h = len({_hour_bucket(r) for r in day_rows})
        pollutant_latest = max((r.end for r in day_rows), default=None)
        valid_hours[pollutant] = covered_hours_24h
        if details.averaging_hours == 24:
            enough = len(day_rows) >= 64 and covered_hours_24h >= 16
            selected = day_rows
            expected = 96
            covered_hours_8h = None
        else:
            window_start = as_of_utc - timedelta(hours=8)
            selected = [r for r in day_rows if window_start < r.end <= as_of_utc]
            covered_hours_8h = len({_hour_bucket(r) for r in selected})
            enough = len(selected) == 32 and covered_hours_8h == 8 and covered_hours_24h >= 16
            expected = 32
        coverage[pollutant] = {
            "valid_intervals": len(selected),
            "expected_intervals": expected,
            "covered_hours_24h": covered_hours_24h,
            "covered_hours_8h": covered_hours_8h,
            "required_covered_hours_24h": 16,
            "last_reading_at": pollutant_latest.isoformat() if pollutant_latest else None,
            "stale": pollutant_latest is None or as_of_utc - pollutant_latest > _MAX_FRESHNESS,
            "eligible": enough,
        }
        if enough:
            valid_averages[pollutant] = _mean([r.value for r in selected])

    calculation = calculate_aqi(valid_averages, valid_hours=valid_hours)
    stale = last_reading is None or as_of_utc - last_reading > _MAX_FRESHNESS
    return {
        "station_id": station_id,
        "as_of": as_of_utc.isoformat().replace("+00:00", "Z"),
        "last_reading_at": last_reading.isoformat().replace("+00:00", "Z") if last_reading else None,
        "stale": stale,
        "pollutant_averages": {
            key: {
                "value": round(value, 6),
                "unit": POLLUTANTS[key].unit,
                "averaging_hours": POLLUTANTS[key].averaging_hours,
            }
            for key, value in valid_averages.items()
        },
        "coverage": coverage,
        "aqi": calculation.as_dict(),
        "row_issues": [issue for issue in (row_issues or []) if not issue.get("station_id") or issue.get("station_id") == station_id],
    }


def evaluate_csv(path: str | Path, *, as_of: datetime | None = None, station_id: str | None = None) -> dict:
    readings, issues = load_csv(path)
    stations = sorted(
        {reading.station_id for reading in readings}
        | {issue["station_id"] for issue in issues if issue.get("station_id")}
    )
    if station_id is not None:
        stations = [value for value in stations if value == station_id]
        if not stations:
            raise ValueError(f"station {station_id!r} has no valid readings")
    station_results = []
    for value in stations:
        if not any(reading.station_id == value for reading in readings) and as_of is None:
            station_results.append({
                "station_id": value,
                "as_of": None,
                "last_reading_at": None,
                "stale": True,
                "pollutant_averages": {},
                "coverage": {},
                "aqi": calculate_aqi({}).as_dict(),
                "row_issues": [issue for issue in issues if issue.get("station_id") == value],
            })
        else:
            station_results.append(evaluate_station(value, readings, as_of=as_of, row_issues=issues))
    return {"stations": station_results}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build CPCB-style AQI results from 15-minute CSV readings.")
    parser.add_argument("csv_path", help="Input CSV file")
    parser.add_argument("--as-of", help="Evaluation time in ISO 8601 with offset, e.g. 2026-11-20T16:00:00+05:30")
    parser.add_argument("--station-id", help="Evaluate one station; by default, evaluate all stations in the CSV")
    args = parser.parse_args()
    try:
        instant = _parse_time(args.as_of) if args.as_of else None
        result = evaluate_csv(args.csv_path, as_of=instant, station_id=args.station_id)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

