import math
import unittest

from breathsee_aqi import AQIDataError, calculate_aqi, calculate_aqi_from_subindices, calculate_sub_index, category_for_aqi


class SubIndexTests(unittest.TestCase):
    def test_cpcb_pm25_examples(self):
        self.assertEqual(calculate_sub_index("pm2_5", 31), 51)
        self.assertEqual(calculate_sub_index("pm2_5", 45), 75)
        self.assertEqual(calculate_sub_index("pm2_5", 60), 100)

    def test_all_pollutant_breakpoints(self):
        expected = {
            "pm10": (50, 100, 250, 350, 430),
            "pm2_5": (30, 60, 90, 120, 250),
            "no2": (40, 80, 180, 280, 400),
            "o3": (50, 100, 168, 208, 748),
            "co": (1, 2, 10, 17, 34),
            "so2": (40, 80, 380, 800, 1600),
            "nh3": (200, 400, 800, 1200, 1800),
            "pb": (0.5, 1, 2, 3, 3.5),
        }
        for pollutant, breakpoints in expected.items():
            with self.subTest(pollutant=pollutant):
                for aqi, concentration in enumerate(breakpoints, start=1):
                    self.assertEqual(calculate_sub_index(pollutant, concentration), (50, 100, 200, 300, 400)[aqi - 1])

    def test_high_values_extend_then_cap(self):
        self.assertGreater(calculate_sub_index("pm10", 500), 400)
        self.assertEqual(calculate_sub_index("pm10", 100_000), 500)

    def test_rejects_bad_observations(self):
        for value in (-1, math.nan, math.inf, True, "12"):
            with self.subTest(value=value), self.assertRaises(AQIDataError):
                calculate_sub_index("pm10", value)
        with self.assertRaises(AQIDataError):
            calculate_sub_index("unknown", 12)


class AggregateTests(unittest.TestCase):
    def test_maximum_valid_subindex(self):
        result = calculate_aqi({"pm2_5": 90, "pm10": 50, "no2": 40})
        self.assertEqual(result.aqi, 200)
        self.assertEqual(result.category, "Moderate")

    def test_missing_pollutant_can_still_yield_subindices_but_not_aqi(self):
        result = calculate_aqi({"pm10": 50, "no2": 40})
        self.assertIsNone(result.aqi)
        self.assertEqual(result.sub_indices, {"pm10": 50, "no2": 50})
        self.assertEqual(result.status, "insufficient_data")

    def test_requires_particulate_pollutant(self):
        result = calculate_aqi({"no2": 40, "so2": 40, "co": 1})
        self.assertIsNone(result.aqi)

    def test_invalid_data_is_ignored_for_aggregation(self):
        result = calculate_aqi({"pm2_5": -2, "pm10": 50, "no2": 40, "so2": 40})
        self.assertEqual(result.aqi, 50)
        self.assertIn("pm2_5", result.invalid)
        self.assertNotIn("pm2_5", result.sub_indices)

    def test_minimum_valid_hours_excludes_only_that_observation(self):
        result = calculate_aqi(
            {"pm10": 50, "no2": 40, "so2": 80},
            valid_hours={"pm10": 15, "no2": 24, "so2": 24},
        )
        self.assertIsNone(result.aqi)
        self.assertNotIn("pm10", result.sub_indices)
        self.assertNotIn("pm10", result.eligible_pollutants)

    def test_reported_subindices_are_aggregated_without_reconversion(self):
        result = calculate_aqi_from_subindices({"pm2_5": 337, "pm10": 202, "no2": 24, "co": 152})
        self.assertEqual(result.aqi, 337)
        self.assertEqual(result.category, "Very Poor")
        self.assertEqual(result.sub_indices["pm2_5"], 337)

    def test_reported_subindices_require_three_and_particulate(self):
        self.assertIsNone(calculate_aqi_from_subindices({"pm2_5": 337, "no2": 24}).aqi)
        self.assertIsNone(calculate_aqi_from_subindices({"no2": 24, "so2": 52, "co": 152}).aqi)
        self.assertIn("pm2_5", calculate_aqi_from_subindices({"pm2_5": 501, "pm10": 202, "no2": 24}).invalid)

    def test_category_edges(self):
        self.assertEqual([category_for_aqi(v) for v in (0, 50, 51, 100, 101, 200, 201, 300, 301, 400, 401, 500)],
                         ["Good", "Good", "Satisfactory", "Satisfactory", "Moderate", "Moderate", "Poor", "Poor", "Very Poor", "Very Poor", "Severe", "Severe"])


if __name__ == "__main__":
    unittest.main()

