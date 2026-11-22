# BreathSee Phase 2 — CSV ingestion and AQI data pipeline

## Milestone delivered

The project can now ingest station readings supplied as 15-minute CSV rows,
validate and normalize them, compute CPCB-period rolling averages, and pass
eligible values into the Phase 1 AQI calculator. The output also reports
coverage, rejected rows, and data freshness so a future app can explain why an
AQI is missing or stale.

## Input format

The prototype accepts the following CSV header:

```csv
station_id,pollutant,start,end,value,unit,calibration_flag,maintenance_flag
```

- `station_id`: station or device identifier.
- `pollutant`: PM10, PM2.5, NO2, O3/Ozone, CO, SO2, NH3 or Pb.
- `start` and `end`: ISO 8601 interval bounds with a UTC offset, such as
  `2026-11-20T00:00:00+05:30`; intervals must be exactly 15 minutes and align
  to quarter-hour boundaries.
- `value`, `unit`: a 15-minute average. The pipeline converts accepted common
  units into the Phase 1 unit for that pollutant.
- `calibration_flag` and `maintenance_flag`: `0` includes the row; `1` excludes
  it. Other flag values are reported as invalid input.

This is a normalized CSV for the prototype, based on CPCB's 15-minute CAAQM
protocol. That protocol specifies 15-minute average rows, fixed quarter-hour
intervals, and calibration/maintenance flags; flagged observations are not to
be averaged. The protocol lists gas conversion factors at 25°C. The pipeline
uses the listed factors for CO (ppm), NO2, SO2, O3 and NH3 (ppb), and supports
mg/m³ ↔ µg/m³ for particulate matter. It does not currently parse the original
station-specific `.txt` layout directly.

## Averaging and eligibility

- PM10, PM2.5, NO2, SO2, NH3 and Pb use the trailing 24-hour window.
- CO and O3 use the trailing 8-hour window. All 32 quarter-hour intervals in
  that window must be present.
- For a sub-index, the pollutant must also have at least 64 valid 15-minute
  intervals spanning at least 16 distinct clock hours over the trailing
  24 hours. The 24-hour pollutants then average their available valid
  intervals (minimum 64); CO/O3 average their complete 8-hour window.
- The result is marked stale if its latest reading is more than one hour before
  its evaluation time. This one-hour threshold is an app-oriented freshness
  choice, not a CPCB AQI breakpoint.
- A single station's readings are aggregated only; the pipeline never averages
  AQI across stations.

CPCB says 24-hour averages are used except for 8-hour CO/O3, and that at least
16 hours of data are required for a sub-index. The stricter complete 8-hour CO/
O3 window is an explicit Phase 2 data-quality choice: it preserves the stated
averaging period while also retaining the CPCB 16-hour coverage check. Confirm
this ingestion convention with the chosen data provider before connecting a
live feed.

## Run the sample

```powershell
python -m breathsee_aqi.pipeline samples/readings_15m.csv
```

Choose an evaluation time explicitly when replaying historical readings:

```powershell
python -m breathsee_aqi.pipeline samples/readings_15m.csv --as-of "2026-11-20T16:00:00+05:30" --station-id "demo-station"
```

The command prints JSON. `stations[].aqi` contains the Phase 1 result;
`pollutant_averages` contains eligible averages and units; `coverage` gives the
valid/expected interval counts; `row_issues` lists rejected CSV rows; and
`stale` plus `last_reading_at` communicate freshness.

## Phase 2 scope and next integration step

This milestone is a file-based adapter and does not connect to CPCB's live
portal, a sensor, or a database. It establishes the normalized data contract
for those adapters. The next integration task is to choose a concrete provider,
map its station metadata and native fields into this CSV/reading contract, and
verify timestamps, units, flags, and coverage against a provider sample.

## Acceptance checks completed

- [x] Read normalized 15-minute CSV rows for one or more stations.
- [x] Validate timezone-aware, quarter-hour interval boundaries and supported
  pollutant names, numeric values, and units.
- [x] Exclude calibration/maintenance rows, malformed observations, and every
  copy of a duplicate interval; include the reason in `row_issues`.
- [x] Convert supported source units to the Phase 1 breakpoint units.
- [x] Apply trailing 24-hour averages to six pollutants and trailing 8-hour
  averages to CO/O3 with explicit coverage rules.
- [x] Pass only eligible averages to the Phase 1 AQI engine and retain all of
  its minimum-pollutant rules.
- [x] Surface data coverage, stale readings, per-row issues and unavailable
  AQI states in a JSON result.
- [x] Run the sample end to end and cover ingestion, conversion, flag handling,
  duplicates, insufficient data, averaging and freshness in automated tests.

The test suite includes constant readings at CPCB breakpoint anchors, a full
8-hour CO window, 16-hour pollutant coverage, calibration exclusion, duplicate
interval rejection, 25°C gas-unit conversions, timezone validation, stale data,
and a short window that returns no AQI.

## Sources

- [CPCB, *Protocol for Data Transmission from CAAQM Stations* (30 April 2015)](https://www.airquality.cpcb.gov.in/ccr_docs/Protocol_CAAQM.pdf)
- [CPCB, *How is AQI calculated?*](https://www.airquality.cpcb.gov.in/ccr_docs/How_AQI_Calculated.pdf)
- [CPCB, *National Air Quality Index* (October 2014)](https://www.cpcb.gov.in/displaypdf.php?id=bmF0aW9uYWwtYWlyLXF1YWxpdHktaW5kZXgvRklOQUwtUkVQT1JUX0FRSV8ucGRm)

