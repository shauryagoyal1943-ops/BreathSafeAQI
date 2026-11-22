# BreathSee launch status

Updated 22 November 2026, 11:18 IST.

## Live data check

The latest official data.gov.in/CPCB sync completed successfully at 11:02 IST.
It fetched 3,871 source rows, stored 3,608 normalized observations, found 263
rows without a pollutant average, and found no invalid rows. The local database
contains 578 stations, all with coordinates, and five distinct observation
times: 16:00 and 21:00 IST on 21 November, then 08:00, 09:00 and 10:00 IST on
22 November. The newest readings are timestamped 10:00 IST (78 minutes old at
the check). All 578 stations currently report `insufficient_data` for overall
AQI; none has enough hourly coverage for a valid composite.

BreathSee displays available pollutant measurements, labels delayed feed data,
and withholds an unsupported overall AQI. This means an overall value such as
**80 — Satisfactory** is not supported by the current station history. A fresh
hosted history must collect enough hourly readings before calculating a
CPCB-style AQI.

## Hosting path

The prepared $0 setup uses the public [BreathSafeAQI repository](https://github.com/shauryagoyal1943-ops/BreathSafeAQI),
GitHub Pages for the static PWA and JSON data, and GitHub Actions for hourly
sync, automated checks and publishing. The app source, sample inputs, tests
and setup guides have been published. The local SQLite database and credentials
are excluded from Git.

The GitHub Pages publishing source must be set to **GitHub Actions** once in
the repository's **Settings → Pages** before a workflow can deploy. The new
workflow is in this workspace and is ready to publish. It separates data
refresh from deployment so successful hourly syncs keep building history even
while Pages is not yet enabled. No public site is live yet. The first hosted
database starts empty and must build coverage from hourly syncs.

At least three eligible pollutants, including PM10 or PM2.5, need the required
CPCB coverage before the composite appears. An empty deployment needs at least
16 successful hourly observations in a 24-hour window for each eligible
pollutant in the best case. Feed gaps and delayed scheduled runs can make the
warm-up take longer. The app withholds the overall value while coverage is
insufficient.

The workflow stores cumulative station history in GitHub Actions cache rather
than the public source repository. It does not prune old SQLite observations;
cache size should be monitored.

## Verification completed

- Python suite: 33 tests passed.
- Browser code syntax checks and nearest-station location checks passed.
- Live sync at 11:02 IST: 3,871 rows fetched, 3,608 observations stored, 263
  rows had no pollutant average, and zero normalized rows were invalid.
- Current live database: 578 stations with coordinates; all 578 correctly
  return `insufficient_data` for overall AQI. Newest source timestamp is
  10:00 IST.
- Static export smoke check: 578 station AQI files and 1,166 site files
  including the GitHub Pages `.nojekyll` marker; all 578 overall AQIs were
  withheld as `insufficient_data`, with zero unsupported numeric values.
- Local API smoke check: `/healthz` reported 578 stations; a real station
  returned `insufficient_data` and `aqi: null`.
- The first GitHub Actions run used the old Cloudflare workflow: source sync
  and static export succeeded, then deployment failed because Cloudflare
  credentials were not configured. The current workspace replaces this path
  with GitHub Pages and adds automated Python and browser checks.
- The new Pages workflow has not yet run in GitHub, and no hosted deployment
  has completed. Enable GitHub Pages in repository settings before its first
  deploy.

The `data/` folder is ignored by Git and was not uploaded. No deployment
credential or data.gov.in API key is committed to the repository.

