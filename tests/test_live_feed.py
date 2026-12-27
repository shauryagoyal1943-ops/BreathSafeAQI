import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from breathsee_aqi.datagov import normalize_record
from breathsee_aqi.storage import AQIStore


class LiveFeedSemanticsTests(unittest.TestCase):
    def test_live_feed_value_is_kept_as_reported_subindex(self):
        record = normalize_record({
            "state": "Delhi",
            "city": "Delhi",
            "station": "Anand Vihar, Delhi - DPCC",
            "pollutant_id": "PM2.5",
            "last_update": "27-12-2026 20:00:00",
            "pollutant_avg": "337",
            "pollutant_unit": "ug/m3",
        })
        self.assertEqual(record["value"], 337)
        self.assertEqual(record["unit"], "AQI points")

    def test_station_aggregate_uses_max_reported_subindex(self):
        at = datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc)
        records = []
        for pollutant, value in (("pm2_5", 337), ("pm10", 202), ("no2", 24)):
            records.append({
                "station_id": "test-station",
                "state": "Delhi",
                "city": "Delhi",
                "station": "Anand Vihar, Delhi - DPCC",
                "pollutant": pollutant,
                "observed_at": at.isoformat(),
                "value": value,
                "unit": "AQI points",
                "source": "test",
            })
        with tempfile.TemporaryDirectory() as folder:
            store = AQIStore(Path(folder) / "breathsee.sqlite3")
            store.upsert_records(records)
            result = store.station_aqi("test-station", now=at)
        self.assertEqual(result["aqi"]["aqi"], 337)
        self.assertEqual(result["aqi"]["category"], "Very Poor")
        self.assertEqual(result["aqi"]["sub_indices"]["pm2_5"], 337)


if __name__ == "__main__":
    unittest.main()
