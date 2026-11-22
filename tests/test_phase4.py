"""HTTP smoke tests for the PWA shell and same-origin API."""

from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.request import urlopen

from breathsee_aqi.api import make_handler
from breathsee_aqi.datagov import normalize_record
from breathsee_aqi.export_static import export_site
from breathsee_aqi.storage import AQIStore
from breathsee_aqi.sync_datagov import start_background_sync


class Phase4HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        store = AQIStore(Path(cls.temp_dir.name) / "test.sqlite3")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.temp_dir.cleanup()

    def test_mobile_app_assets_are_served(self):
        expected = {
            "/": "text/html",
            "/app.js": "javascript",
            "/location.mjs": "javascript",
            "/styles.css": "text/css",
            "/manifest.webmanifest": "application/manifest+json",
            "/sw.js": "javascript",
            "/icon.svg": "image/svg+xml",
        }
        for path, expected_type in expected.items():
            with self.subTest(path=path):
                with urlopen(self.base_url + path, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(expected_type, response.headers.get("Content-Type", ""))
                    self.assertGreater(len(response.read()), 0)

    def test_health_and_empty_station_api(self):
        with urlopen(self.base_url + "/healthz", timeout=5) as response:
            self.assertEqual(json.loads(response.read()), {
                "status": "ok", "station_count": 0, "latest_reading": None,
            })
        with urlopen(self.base_url + "/api/v1/stations", timeout=5) as response:
            self.assertEqual(json.loads(response.read()), {"stations": []})
        with urlopen(self.base_url + "/api/v1/stations.json", timeout=5) as response:
            self.assertEqual(json.loads(response.read()), {"stations": []})

    def test_sync_loop_rejects_too_frequent_refresh(self):
        with self.assertRaisesRegex(ValueError, "at least 60"):
            start_background_sync(AQIStore(Path(self.temp_dir.name) / "interval.sqlite3"), interval_seconds=59)

    def test_static_export_contains_relative_pwa_and_station_json(self):
        store = AQIStore(Path(self.temp_dir.name) / "export.sqlite3")
        now_ist = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=5, minutes=30)))
        row = {
            "state": "Delhi", "city": "Delhi", "station": "Static Test CPCB",
            "last_update": now_ist.strftime("%d-%m-%Y %H:%M:%S"), "latitude": "28.6", "longitude": "77.2",
            "pollutant_id": "PM2.5", "avg_value": "31", "min_value": "25", "max_value": "42",
        }
        station = normalize_record(row)
        store.upsert_records([station])
        output = Path(self.temp_dir.name) / "site"
        result = export_site(store, output)
        self.assertEqual(result["station_count"], 1)
        self.assertIn('./app.js', (output / "index.html").read_text(encoding="utf-8"))
        self.assertTrue((output / "location.mjs").exists())
        headers = (output / "_headers").read_text(encoding="utf-8")
        self.assertIn("/api/*", headers)
        self.assertIn("Cache-Control: no-store", headers)
        station_list = json.loads((output / "api/v1/stations.json").read_text(encoding="utf-8"))
        self.assertEqual(station_list["stations"][0]["station_id"], station["station_id"])
        aqi = json.loads((output / "api/v1" / "stations" / station["station_id"] / "aqi.json").read_text(encoding="utf-8"))
        self.assertIsNone(aqi["aqi"]["aqi"])


if __name__ == "__main__":
    unittest.main()

