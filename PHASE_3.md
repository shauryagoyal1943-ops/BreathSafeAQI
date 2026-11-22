# BreathSee Phase 3 — CPCB data sync, SQLite history and JSON API

## Milestone delivered

BreathSee can fetch station-level pollutant snapshots from CPCB's real-time
AQI resource published on data.gov.in, normalize them into the Phase 1 units,
store them in SQLite, calculate rolling AQI when sufficient hourly coverage is
available, and serve stations, current AQI and history through a versioned JSON
API.

The data.gov.in catalog identifies CPCB/MoEFCC as the source and describes the
resource as real-time, station-level air-quality data with hourly granularity.
The current resource schema exposes per-pollutant `min_value`, `max_value`,
`avg_value`, station coordinates and `last_update` (older schema field aliases
are also accepted). This service stores each reported average as a dated
hourly observation; it does not treat the provider's snapshot as a historical
archive. The API key in the official resource link is used as a fallback; set
your own data.gov.in key in `BREATHSEE_DATA_GOV_API_KEY` for production to avoid
depending on a shared public key and its rate limits.

## Configure and synchronize

1. For production, obtain a data.gov.in API key from the Government Open Data
   Platform and set it in the current PowerShell session (keep the key private):

   ```powershell
   $env:BREATHSEE_DATA_GOV_API_KEY = "your-data-gov-in-key"
   ```

   Local development can use the public key embedded in the official resource
   catalog link automatically; an explicit environment key takes precedence.

2. Fetch and persist the latest resource snapshot:

   ```powershell
   python -m breathsee_aqi.sync_datagov --state Delhi --city Delhi
   ```

   Omit `--state` and `--city` to sync all pages. The default database is
   `data/breathsee.sqlite3`; pass `--db` to use another path.

3. Start the read-only API:

   ```powershell
   python -m breathsee_aqi.api
   ```

   It binds to `127.0.0.1:8000` by default. The server remains local until it
   is intentionally deployed behind an appropriate hosting and access setup.

For automatic refreshes, use the watch mode with an interval that matches the
source's hourly granularity:

```powershell
python -m breathsee_aqi.sync_datagov --watch --interval-seconds 3600 --state Delhi --city Delhi
```

Stop the process with Ctrl+C. Each run upserts the latest source record by
station, pollutant and timestamp, so repeated runs do not duplicate a reading.

## API endpoints

| Method and path | Response |
|---|---|
| `GET /healthz` | Service health |
| `GET /api/v1/stations` | Station ids, names, locations and latest stored update |
| `GET /api/v1/stations/{station_id}/aqi` | Current rolling averages, coverage, freshness, AQI and category |
| `GET /api/v1/stations/{station_id}/history?limit=48` | Latest provider readings; `limit` can be 1–1000 |

Station ids are stable hashes derived from provider state, city and station
name. The AQI endpoint returns `status: insufficient_data` until the stored
hourly history meets coverage rules. It reports which pollutant windows are
eligible and includes station and pollutant update timestamps.

## Calculation and source assumptions

- The resource's hourly `pollutant_avg` is treated as an hourly average. CPCB's
  AQI guidance requires 24-hour pollutant averages except for 8-hour CO/O3, and
  at least 16 hours of data for a sub-index.
- For 24-hour pollutants, the store averages available observations in the
  trailing 24 hours once at least 16 distinct hourly readings exist. CO and O3
  need 8 distinct hourly readings in the trailing 8 hours and 16-hour coverage
  in the trailing 24 hours.
- A naive provider timestamp is interpreted as Indian Standard Time (UTC+05:30)
  and stored in UTC. Provider timestamps with explicit offsets keep their
  specified offset.
- If the resource omits a pollutant unit, the Phase 1 expected unit is assumed
  and `unit_assumed` is retained in history. CPCB's documented 25°C gas
  conversion factors are used for supported ppb/ppm units.
- AQI is calculated by BreathSee from pollutant readings and the Phase 1 CPCB
  breakpoints. The service does not use or imply an official composite AQI
  field from the data resource.
- The API is a local prototype, has no user authentication, and should not be
  exposed publicly until deployment access controls and rate limits are added.

## Verification

The standard-library test suite covers source timestamps and units, station
identity, API pagination, database upserts, rolling hourly AQI, endpoint
responses, not-found handling and invalid history limits. Provider HTTP calls
are mocked in tests; a live sync requires the user's own API key.

## Sources

- [CPCB / data.gov.in — Real-time Air Quality Index catalog](https://www.data.gov.in/catalog/real-time-air-quality-index)
- [CPCB / data.gov.in — Real-time Air Quality Index resource](https://www.data.gov.in/resource/real-time-air-quality-index-various-locations)
- [CPCB — How is AQI calculated?](https://www.airquality.cpcb.gov.in/ccr_docs/How_AQI_Calculated.pdf)
- [CPCB — Protocol for Data Transmission from CAAQM Stations](https://www.airquality.cpcb.gov.in/ccr_docs/Protocol_CAAQM.pdf)

