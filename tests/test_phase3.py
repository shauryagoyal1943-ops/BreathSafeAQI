import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from breathsee_aqi.api import route_get
from breathsee_aqi.datagov import extract_published_api_key, fetch_records, normalize_record, parse_provider_time
from breathsee_aqi.storage import AQIStore
from breathsee_aqi.sync_datagov import sync_once


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


class Phase3Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.store = AQIStore(Path(self.temp_dir.name) / "test.sqlite3")

    def source_row(self, pollutant="PM10", value=50, unit="µg/m³", time="20-11-2026 16:00:00"):
        return {
            "state": "Delhi", "city": "Delhi", "station": "Demo Monitor, Delhi - CPCB",
            "last_update": time, "latitude": "28.6", "longitude": "77.2",
            "pollutant_id": pollutant, "pollutant_min": value, "pollutant_max": value,
            "pollutant_avg": value, "pollutant_unit": unit,
        }

    def test_provider_timestamp_is_treated_as_ist(self):
        parsed = parse_provider_time("20-11-2026 16:00:00")
        self.assertEqual(parsed, datetime(2026, 11, 20, 10, 30, tzinfo=timezone.utc))

    def test_normalize_record_maps_identity_and_units(self):
        row = normalize_record(self.source_row("PM10", "0.05", "mg/m3"))
        self.assertTrue(row["station_id"].startswith("cpcb-"))
        self.assertEqual(row["pollutant"], "pm10")
        self.assertEqual(row["unit"], "AQI points")
        self.assertAlmostEqual(row["value"], 0.05)

    def test_normalize_current_catalog_field_names(self):
        source = {
            "state": "Delhi", "city": "Delhi", "station": "Monitor, Delhi - CPCB",
            "last_update": "21-11-2026 16:00:00", "latitude": "28.6", "longitude": "77.2",
            "pollutant_id": "PM2.5", "avg_value": "31", "min_value": "25", "max_value": "42",
        }
        row = normalize_record(source)
        self.assertEqual(row["pollutant"], "pm2_5")
        self.assertEqual(row["value"], 31)
        self.assertEqual(row["minimum"], 25)
        self.assertEqual(row["maximum"], 42)
        self.assertFalse(row["unit_assumed"])
        self.assertEqual(row["unit"], "AQI points")

    def test_extracts_key_from_catalog_api_url_without_logging_it(self):
        page = 'field_datafile_url:"https:\\u002F\\u002Fapi.data.gov.in\\u002Fresource\\u002Fid?api-key=public-test&amp;offset=0"'
        self.assertEqual(extract_published_api_key(page), "public-test")

    def test_missing_current_catalog_average_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "no valid pollutant average"):
            normalize_record({**self.source_row(), "pollutant_avg": None})

    def test_fetch_client_paginates_and_passes_filters(self):
        urls = []
        def opener(url, timeout):
            urls.append(url)
            offset = 0 if "offset=0" in url else 1
            payload = {"status": "ok", "total": 2, "records": [{"n": offset}]}
            return FakeResponse(payload)
        records = fetch_records("test-key", state="Delhi", page_size=1, opener=opener)
        self.assertEqual(records, [{"n": 0}, {"n": 1}])
        self.assertEqual(len(urls), 2)
        self.assertTrue(all("filters%5Bstate%5D=Delhi" in url for url in urls))

    def test_sync_persists_normalized_rows(self):
        result = sync_once(self.store, "test-key", fetcher=lambda *args, **kwargs: [self.source_row()])
        self.assertEqual(result["fetched"], 1)
        self.assertEqual(result["stored"], 1)
        self.assertFalse(result["issues"])
        self.assertEqual(len(self.store.list_stations()), 1)

    def test_api_returns_station_and_hourly_aqi(self):
        station = None
        # Keep the generated observations current as the test calendar advances.
        as_of = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        provider_rows = []
        for pollutant, value, unit in (("PM10", 50, "µg/m³"), ("PM2.5", 30, "µg/m³"),
                                       ("NO2", 40, "µg/m³"), ("CO", 1, "mg/m³")):
            for hour in range(16):
                timestamp = as_of - timedelta(hours=15 - hour)
                provider_rows.append(normalize_record(self.source_row(
                    pollutant, value, unit, timestamp.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%d-%m-%Y %H:%M:%S")
                )))
                station = provider_rows[-1]["station_id"]
        self.store.upsert_records(provider_rows)

        status, stations_payload = route_get("/api/v1/stations", {}, self.store)
        self.assertEqual(status, 200)
        self.assertEqual(stations_payload["stations"][0]["station_id"], station)

        status, aqi_payload = route_get(f"/api/v1/stations/{station}/aqi", {}, self.store)
        self.assertEqual(status, 200)
        self.assertEqual(aqi_payload["aqi"]["aqi"], 50)
        self.assertEqual(aqi_payload["aqi"]["category"], "Good")
        self.assertIn("coverage", aqi_payload)
        self.assertEqual(aqi_payload["latest_observations"]["pm10"]["value"], 50)

        status, history_payload = route_get(f"/api/v1/stations/{station}/history", {"limit": ["2"]}, self.store)
        self.assertEqual(status, 200)
        self.assertEqual(len(history_payload["readings"]), 2)

    def test_unknown_station_and_bad_history_limit(self):
        status, payload = route_get("/api/v1/stations/missing/aqi", {}, self.store)
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "station_not_found")
        normalized = normalize_record(self.source_row())
        self.store.upsert_records([normalized])
        status, payload = route_get(f"/api/v1/stations/{normalized['station_id']}/history", {"limit": ["big"]}, self.store)
        self.assertEqual(status, 400)

    def test_latest_reported_subindex_is_available_before_overall_aqi(self):
        current_time = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=5, minutes=30)))
        timestamp = current_time.strftime("%d-%m-%Y %H:%M:%S")
        row = normalize_record(self.source_row("PM2.5", value=31, time=timestamp))
        self.store.upsert_records([row])
        status, payload = route_get(f"/api/v1/stations/{row['station_id']}/aqi", {}, self.store)
        self.assertEqual(status, 200)
        self.assertIsNone(payload["aqi"]["aqi"])
        self.assertEqual(payload["latest_observations"]["pm2_5"]["value"], 31)
        self.assertTrue(payload["coverage"]["pm2_5"]["reported"])
        self.assertTrue(payload["coverage"]["pm2_5"]["eligible"])
        self.assertEqual(payload["latest_observations"]["pm2_5"]["unit"], "AQI points")


if __name__ == "__main__":
    unittest.main()

