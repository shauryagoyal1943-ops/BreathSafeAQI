"""Small read-only JSON API for the mobile app prototype."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
import os
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .storage import AQIStore
from .sync_datagov import start_background_sync

APP_DIR = Path(__file__).resolve().parent.parent / "app"
APP_FILES = {
    "/": "index.html", "/index.html": "index.html", "/app.js": "app.js",
    "/styles.css": "styles.css", "/manifest.webmanifest": "manifest.webmanifest",
    "/sw.js": "sw.js", "/icon.svg": "icon.svg", "/location.mjs": "location.mjs",
}


def route_get(path: str, query: dict[str, list[str]], store: AQIStore) -> tuple[int, dict]:
    """Pure route function, kept separate so endpoint behavior is easy to test."""
    if path.endswith(".json"):
        path = path[:-5]
    if path == "/healthz":
        stations = store.list_stations()
        latest = max((station["last_update"] for station in stations if station["last_update"]), default=None)
        return 200, {"status": "ok", "station_count": len(stations), "latest_reading": latest}
    if path == "/api/v1/stations":
        return 200, {"stations": store.list_stations()}

    prefix = "/api/v1/stations/"
    if not path.startswith(prefix):
        return 404, {"error": "not_found"}
    parts = path[len(prefix):].split("/")
    if len(parts) != 2 or parts[1] not in {"aqi", "history"}:
        return 404, {"error": "not_found"}
    station_id = parts[0]
    if not store.has_station(station_id):
        return 404, {"error": "station_not_found", "station_id": station_id}
    if parts[1] == "aqi":
        return 200, store.station_aqi(station_id) or {"error": "station_not_found"}

    try:
        limit = int(query.get("limit", ["48"])[0])
    except ValueError:
        return 400, {"error": "invalid_limit", "message": "limit must be an integer"}
    if not 1 <= limit <= 1000:
        return 400, {"error": "invalid_limit", "message": "limit must be between 1 and 1000"}
    return 200, {"station_id": station_id, "readings": store.history(station_id, limit)}


def make_handler(store: AQIStore):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            filename = APP_FILES.get(parsed.path)
            if filename:
                content = (APP_DIR / filename).read_bytes()
                mime = "application/manifest+json" if filename.endswith(".webmanifest") else mimetypes.guess_type(filename)[0] or "application/octet-stream"
                if filename.endswith((".js", ".mjs")):
                    mime = "text/javascript"
                self.send_response(200)
                self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith("text/") or "javascript" in mime or "json" in mime else mime)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(content)
                return
            status, payload = route_get(parsed.path, parse_qs(parsed.query), store)
            body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the BreathSee mobile-ready AQI API.")
    parser.add_argument("--db", default=os.environ.get("BREATHSEE_DB_PATH", "data/breathsee.sqlite3"), help="SQLite database path")
    parser.add_argument("--host", default=os.environ.get("BREATHSEE_HOST", "127.0.0.1"), help="Bind address; local-only by default")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    store = AQIStore(Path(args.db))
    sync_interval = int(os.environ.get("BREATHSEE_SYNC_INTERVAL_SECONDS", "0"))
    if sync_interval:
        start_background_sync(store, interval_seconds=sync_interval)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(store))
    print(f"BreathSee API listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

