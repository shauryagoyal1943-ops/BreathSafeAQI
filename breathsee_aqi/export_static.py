"""Export the PWA and read-only JSON endpoints for free static hosting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from .storage import AQIStore

APP_DIR = Path(__file__).resolve().parent.parent / "app"


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def export_site(store: AQIStore, output_dir: str | Path) -> dict:
    """Write app assets and static API files to a fresh output directory."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(APP_DIR, output, dirs_exist_ok=True)

    stations = store.list_stations()
    api_root = output / "api" / "v1"
    _write_json(api_root / "stations.json", {"stations": stations})
    for station in stations:
        station_id = station["station_id"]
        station_root = api_root / "stations" / station_id
        result = store.station_aqi(station_id)
        _write_json(station_root / "aqi.json", result or {"error": "station_not_found"})
        _write_json(station_root / "history.json", {
            "station_id": station_id,
            "readings": store.history(station_id, limit=1000),
        })
    return {"station_count": len(stations), "output_dir": str(output.resolve())}


def main() -> int:
    parser = argparse.ArgumentParser(description="Export BreathSee to a static website with precomputed station JSON.")
    parser.add_argument("--db", default="data/breathsee.sqlite3", help="SQLite database path")
    parser.add_argument("--output", required=True, help="Output directory for the website")
    args = parser.parse_args()
    result = export_site(AQIStore(Path(args.db)), args.output)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

