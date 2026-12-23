"""One-shot synchronization from the data.gov.in CPCB resource into SQLite."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import threading
import time

from .datagov import fetch_records, get_api_key, normalize_record
from .storage import AQIStore


def sync_once(store: AQIStore, api_key: str, *, state: str | None = None, city: str | None = None,
              fetcher=fetch_records) -> dict:
    source_rows = fetcher(api_key, state=state, city=city)
    normalized = []
    issues = []
    missing_averages = 0
    for index, row in enumerate(source_rows, start=1):
        try:
            normalized.append(normalize_record(row))
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ValueError) and "no valid pollutant average" in str(exc):
                missing_averages += 1
            else:
                issues.append({"record": index, "reason": str(exc)})
    stored = store.upsert_records(normalized) if normalized else 0
    return {"fetched": len(source_rows), "stored": stored, "missing_averages": missing_averages, "issues": issues}


def _summary(result: dict) -> dict:
    return {
        "fetched": result["fetched"],
        "stored": result["stored"],
        "missing_averages": result["missing_averages"],
        "invalid_records": len(result["issues"]),
        "issue_examples": result["issues"][:5],
    }


def start_background_sync(store: AQIStore, *, interval_seconds: int = 3600) -> threading.Thread:
    """Start a daemon that refreshes the official feed in this service process.

    Keeping the importer beside the API lets a single hosted service own the
    SQLite file. This is useful on hosts where a persistent disk belongs to
    only one service instance.
    """
    if interval_seconds < 60:
        raise ValueError("interval_seconds must be at least 60")

    def run() -> None:
        while True:
            try:
                api_key = get_api_key()
                if not api_key:
                    print(json.dumps({"sync_error": "api_key_unavailable"}), file=sys.stderr, flush=True)
                else:
                    result = sync_once(store, api_key)
                    print(json.dumps(_summary(result)), flush=True)
            except Exception as exc:
                # Do not print exception text: provider URLs can contain API keys.
                print(json.dumps({"sync_error": type(exc).__name__}), file=sys.stderr, flush=True)
            time.sleep(interval_seconds)

    thread = threading.Thread(target=run, name="breathsee-cpcb-sync", daemon=True)
    thread.start()
    return thread


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch the latest CPCB station snapshot into BreathSee SQLite storage.")
    parser.add_argument("--db", default=os.environ.get("BREATHSEE_DB_PATH", "data/breathsee.sqlite3"), help="SQLite database path")
    parser.add_argument("--state", help="Optional exact state filter used by data.gov.in")
    parser.add_argument("--city", help="Optional exact city filter used by data.gov.in")
    parser.add_argument("--watch", action="store_true", help="Repeat the sync until stopped")
    parser.add_argument("--interval-seconds", type=int, default=3600, help="Delay between watch syncs (default: 3600)")
    args = parser.parse_args()
    diagnostics = []
    api_key = get_api_key(diagnostics=diagnostics)
    if not api_key:
        print("Could not resolve the official data.gov.in resource API link. Set BREATHSEE_DATA_GOV_API_KEY or try again later.", file=sys.stderr)
        for message in diagnostics:
            print(f"Catalog lookup {message}.", file=sys.stderr)
        return 2
    if args.interval_seconds < 60:
        print("--interval-seconds must be at least 60.", file=sys.stderr)
        return 2
    store = AQIStore(Path(args.db))
    if args.watch:
        print("Watching the CPCB data.gov.in feed. Press Ctrl+C to stop.")
        try:
            while True:
                try:
                    result = sync_once(store, api_key, state=args.state, city=args.city)
                    print(json.dumps(_summary(result)))
                except Exception as exc:
                    # Provider errors can echo the request URL, which includes the API key.
                    print(json.dumps({"sync_error": type(exc).__name__}), file=sys.stderr)
                time.sleep(args.interval_seconds)
        except KeyboardInterrupt:
            return 0
    try:
        result = sync_once(store, api_key, state=args.state, city=args.city)
        print(json.dumps(_summary(result), indent=2))
        return 0
    except Exception as exc:
        # Provider errors can echo the request URL, which includes the API key.
        print(f"Sync failed ({type(exc).__name__}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

