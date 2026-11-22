import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from breathsee_aqi.pipeline import evaluate_csv, evaluate_station, load_csv


OFFSET = timezone(timedelta(hours=5, minutes=30))
AS_OF = datetime(2026, 11, 20, 16, 0, tzinfo=OFFSET)


def readings_for(*pollutants, values=None, periods=64, station="station-1"):
    values = values or {}
    rows = []
    first_end = AS_OF - timedelta(minutes=15 * (periods - 1))
    for pollutant in pollutants:
        for index in range(periods):
            end = first_end + timedelta(minutes=15 * index)
            start = end - timedelta(minutes=15)
            rows.append({
                "station_id": station,
                "pollutant": pollutant,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "value": str(values.get(pollutant, 10)),
                "unit": "mg/m³" if pollutant == "CO" else "µg/m³",
                "calibration_flag": "0",
                "maintenance_flag": "0",
            })
    return rows


class PipelineTests(unittest.TestCase):
    def write_csv(self, rows):
        temp = tempfile.NamedTemporaryFile("w", newline="", encoding="utf-8", suffix=".csv", delete=False)
        with temp:
            writer = csv.DictWriter(temp, fieldnames=[
                "station_id", "pollutant", "start", "end", "value", "unit", "calibration_flag", "maintenance_flag",
            ])
            writer.writeheader()
            writer.writerows(rows)
        self.addCleanup(Path(temp.name).unlink, missing_ok=True)
        return temp.name

    def test_24_hour_averages_feed_phase1(self):
        path = self.write_csv(readings_for("PM10", "PM2.5", "NO2", values={"PM10": 50, "PM2.5": 30, "NO2": 40}))
        result = evaluate_csv(path, as_of=AS_OF)["stations"][0]
        self.assertEqual(result["aqi"]["aqi"], 50)
        self.assertEqual(result["pollutant_averages"]["pm10"]["value"], 50)
        self.assertEqual(result["coverage"]["pm10"]["valid_intervals"], 64)
        self.assertFalse(result["stale"])

    def test_8_hour_pollutant_needs_full_window_and_16_hour_day_coverage(self):
        path = self.write_csv(readings_for("PM10", "NO2", "SO2", "CO", values={"CO": 1}))
        result = evaluate_csv(path, as_of=AS_OF)["stations"][0]
        self.assertEqual(result["coverage"]["co"]["valid_intervals"], 32)
        self.assertEqual(result["pollutant_averages"]["co"]["value"], 1)

    def test_calibration_flagged_rows_are_excluded(self):
        rows = readings_for("PM10", "NO2", "SO2")
        for row in rows[:4]:
            row["calibration_flag"] = "1"
        path = self.write_csv(rows)
        readings, issues = load_csv(path)
        self.assertEqual(len(readings), 64 * 3 - 4)
        self.assertEqual(sum("calibration or maintenance" in issue["reason"] for issue in issues), 4)

    def test_duplicate_intervals_exclude_all_copies(self):
        rows = readings_for("PM10")
        rows.append(dict(rows[0]))
        path = self.write_csv(rows)
        readings, issues = load_csv(path)
        self.assertEqual(len(readings), 63)
        self.assertEqual(sum("duplicate interval" in issue["reason"] for issue in issues), 2)

    def test_unit_conversion_from_cpcb_protocol(self):
        rows = readings_for("CO", "NO2", "PM10")
        for row in rows:
            if row["pollutant"] == "CO":
                row["value"], row["unit"] = "1", "ppm"
            elif row["pollutant"] == "NO2":
                row["value"], row["unit"] = "10", "ppb"
            elif row["pollutant"] == "PM10":
                row["value"], row["unit"] = "0.02", "mg/m3"
        readings, issues = load_csv(self.write_csv(rows))
        self.assertFalse(issues)
        by_pollutant = {r.pollutant: r.value for r in readings}
        self.assertAlmostEqual(by_pollutant["co"], 1.145)
        self.assertAlmostEqual(by_pollutant["no2"], 18.8)
        self.assertAlmostEqual(by_pollutant["pm10"], 20)

    def test_missing_timestamp_offset_is_reported(self):
        rows = readings_for("PM10")
        rows[0]["start"] = rows[0]["start"][:-6]
        issues = load_csv(self.write_csv(rows))[1]
        self.assertTrue(any("timezone offset" in issue["reason"] for issue in issues))

    def test_as_of_staleness_is_explicit(self):
        from breathsee_aqi.pipeline import Reading
        now = AS_OF.astimezone(timezone.utc)
        readings = [Reading("s", "pm10", now - timedelta(minutes=90), now - timedelta(minutes=75), 10, "µg/m³")]
        result = evaluate_station("s", readings, as_of=now)
        self.assertTrue(result["stale"])

    def test_insufficient_window_reports_unavailable_aqi(self):
        rows = readings_for("PM10", "PM2.5", "NO2", periods=60)
        result = evaluate_csv(self.write_csv(rows), as_of=AS_OF)["stations"][0]
        self.assertIsNone(result["aqi"]["aqi"])
        self.assertFalse(result["pollutant_averages"])
        self.assertFalse(result["coverage"]["pm10"]["eligible"])

    def test_all_flagged_station_is_reported_not_dropped(self):
        rows = readings_for("PM10")
        for row in rows:
            row["calibration_flag"] = "1"
        result = evaluate_csv(self.write_csv(rows))["stations"][0]
        self.assertEqual(result["station_id"], "station-1")
        self.assertEqual(result["aqi"]["status"], "insufficient_data")
        self.assertEqual(len(result["row_issues"]), 64)


if __name__ == "__main__":
    unittest.main()

