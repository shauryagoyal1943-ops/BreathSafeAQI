# BreathSee Indian AQI — Phases 1–4

A small, dependency-free Python engine for India's National Air Quality Index
(IND-AQI). It calculates all available pollutant sub-indices, then reports the
largest eligible sub-index as the overall AQI.

## Quick start

Python 3.10 or newer is recommended. From the project folder, run:

```powershell
Get-Content samples/clean_day.json | python -m breathsee_aqi
```

Phase 2 adds a CPCB-style 15-minute CSV pipeline. Run the bundled sample with:

```powershell
python -m breathsee_aqi.pipeline samples/readings_15m.csv
```

See [Phase 2 pipeline notes](PHASE_2.md) for the CSV contract, validation,
averaging and output fields.

Phase 3 adds a CPCB/data.gov.in snapshot sync, SQLite history and a JSON API.
See [Phase 3 service notes](PHASE_3.md) for setup and endpoints.

Phase 4 adds an installable, mobile-first app served locally by the Python
service or published to GitHub Pages as a free static site. See [Phase 4 app notes](PHASE_4.md)
for local run, install, container, and GitHub Pages publishing instructions.

See [current launch status](LAUNCH_STATUS.md) for the verified live-feed
coverage and deployment prerequisites.

The bundled `clean_day.json` is a fixed calculation example, not a live
station reading. The mobile app never uses this sample; it shows no overall AQI when current
CPCB pollutant sub-indices are missing or stale.

Expected output for that sample input:

```json
{
  "aqi": 80,
  "category": "Satisfactory",
  "sub_indices": {
    "pm10": 80,
    "pm2_5": 75,
    "no2": 75,
    "co": 40,
    "so2": 25
  },
  "invalid": {},
  "missing": ["o3", "nh3", "pb"],
  "eligible_pollutants": ["pm10", "pm2_5", "no2", "co", "so2"],
  "status": "calculated"
}
```

Or call it from Python:

```python
from breathsee_aqi import calculate_aqi

result = calculate_aqi({"pm2_5": 45, "pm10": 80, "no2": 60})
print(result.aqi, result.category)  # 80 Satisfactory
print(result.sub_indices["pm2_5"]) # 75
print(result.sub_indices)          # each pollutant's sub-index
```

Use these pollutant keys: `pm10`, `pm2_5`, `no2`, `o3`, `co`, `so2`, `nh3`,
and `pb`. Concentrations are numeric values in the units shown below. The
calculator expects already averaged concentrations; it does not process raw
hourly readings.

## CPCB breakpoint table used

The table gives concentration breakpoints for the IND-AQI categories. The
engine interpolates linearly between the category anchor points, as in CPCB's
sub-index formula. The AQI anchors are 0, 50, 100, 200, 300 and 400.

| Pollutant | CPCB averaging period | Unit | Concentration anchors at AQI 0 / 50 / 100 / 200 / 300 / 400 |
|---|---:|---|---|
| PM10 | 24 h | µg/m³ | 0 / 50 / 100 / 250 / 350 / 430 |
| PM2.5 | 24 h | µg/m³ | 0 / 30 / 60 / 90 / 120 / 250 |
| NO2 | 24 h | µg/m³ | 0 / 40 / 80 / 180 / 280 / 400 |
| O3 | 8 h | µg/m³ | 0 / 50 / 100 / 168 / 208 / 748* |
| CO | 8 h | mg/m³ | 0 / 1 / 2 / 10 / 17 / 34 |
| SO2 | 24 h | µg/m³ | 0 / 40 / 80 / 380 / 800 / 1600 |
| NH3 | 24 h | µg/m³ | 0 / 200 / 400 / 800 / 1200 / 1800 |
| Pb | 24 h | µg/m³ | 0 / 0.5 / 1 / 2 / 3 / 3.5 |

The anchors follow Table 3.11 of CPCB's 2014 *National Air Quality Index*
report. CPCB's current “About the National Air Quality Index” and “How is AQI
calculated?” references confirm the eight pollutants, concentration ranges,
averaging periods, interpolation formula, maximum-sub-index rule, and data
eligibility rule. The FAQ says at least three pollutants are required, one of
which must be PM10 or PM2.5, and at least 16 hours of data are needed for a
sub-index. Sub-indices can still be shown when the overall AQI is unavailable.

*The CPCB table marks O3's 748 µg/m³ severe breakpoint with a footnote:
one-hour monitoring is for mathematical calculation only. Normal O3 input is
the 8-hour average; this implementation retains the published numeric anchor
and flags the averaging-period limitation for callers to account for.

## Live CPCB feed interpretation

The live data.gov.in resource is titled “Real time Air Quality Index from
various locations” and publishes one row per station and pollutant with
`pollutant_min`, `pollutant_max`, and `pollutant_avg`. For BreathSee's live
integration, these are treated as CPCB-reported pollutant sub-indices, not raw
concentrations. Applying the breakpoint table to them again would convert an
already-calculated index twice.

This interpretation was checked against CPCB's official All India AQI
Dashboard for Anand Vihar, Delhi, on 27 December 2026 at 8:00 PM IST: the
data.gov.in PM2.5 `pollutant_avg` was 337, and the CPCB dashboard showed a
station AQI of 337 with PM2.5 as the prominent pollutant shortly after that
time. BreathSee now uses the highest fresh reported pollutant sub-index
directly. The independent Phase 1 calculator and Phase 2 CSV pipeline continue
to accept concentrations and calculate sub-indices from the CPCB breakpoint
table.

## Calculation and data handling choices

- Piecewise linear interpolation uses the six concentration anchors above.
- Integer sub-indices are floored. This reproduces CPCB's published example:
  PM2.5 at 31 µg/m³ gives 51, and at 45 µg/m³ gives 75.
- Above the final concentration anchor, the last segment's slope is extended;
  the result is capped at 500, the top of the published index scale. CPCB marks
  the severe pollutant ranges with `+` but does not publish a finite upper
  concentration anchor. This extension and cap are an explicit engineering
  choice for stable app output, not a separately stated CPCB rule.
- Negative, non-finite, boolean, text, and missing observations never enter
  sub-index calculations or AQI aggregation. Invalid observations are listed
  in `invalid`; missing pollutant keys or `null` values are listed in `missing`.
- A valid concentration gets a sub-index if there are too few pollutants
  overall. Each sub-index requires at least 16 valid hours, and overall AQI
  requires at least three eligible pollutants including PM10 or PM2.5.
- If `valid_hours` is omitted, a provided concentration is assumed to have
  passed the data-duration check. Pass an hours-by-pollutant mapping when that
  information is available.
- The Phase 1 API accepts already averaged concentrations. The Phase 2 CSV
  pipeline normalizes supported units, checks source flags and computes rolling
  averages from 15-minute readings before calling the Phase 1 API.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

## Sources

- [CPCB, *National Air Quality Index* (October 2014), especially §2.2.1,
  Table 3.11 and the IND-AQI interpretation example](https://www.cpcb.gov.in/displaypdf.php?id=bmF0aW9uYWwtYWlyLXF1YWxpdHktaW5kZXgvRklOQUwtUkVQT1JUX0FRSV8ucGRm)
- [CPCB, *About the National Air Quality Index*](https://airquality.cpcb.gov.in/ccr_docs/About_AQI.pdf)
- [CPCB, *How is AQI calculated?*](https://www.cpcb.nic.in/displaypdf.php?id=bmF0aW9uYWwtYWlyLXF1YWxpdHktaW5kZXgvSG93X0FRSV9DYWxjdWxhdGVkLnBkZg%3D%3D)
- [CPCB, *Protocol for Data Transmission from CAAQM Stations*](https://www.airquality.cpcb.gov.in/ccr_docs/Protocol_CAAQM.pdf)
- [CPCB real-time AQI dataset on data.gov.in](https://www.data.gov.in/catalog/real-time-air-quality-index)

The implementation applies the CPCB table as published in those sources and
does not claim that the breakpoint reference is a replacement for future CPCB
revisions.

