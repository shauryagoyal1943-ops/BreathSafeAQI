# BreathSee launch status

Updated 22 November 2026, 18:24 IST.

## Current state

The [public BreathSafeAQI repository](https://github.com/shauryagoyal1943-ops/BreathSafeAQI)
contains the web/mobile PWA, Python API and AQI engine, tests, and setup guides.
The public site is not live yet. No current CPCB observations have been
collected in the hosted workflow database.

The latest GitHub Actions run was [run 2](https://github.com/shauryagoyal1943-ops/BreathSafeAQI/actions/runs/44991420976)
on 22 November. Its Python tests, browser checks, and static export commands
completed, but the CPCB key lookup failed. Because the workflow did not yet
reject an empty export, it uploaded an artifact containing zero stations. The
Pages deployment then failed because the repository has not enabled Pages with
the **GitHub Actions** source. The current workflow change adds a check that
stops before upload if no stations are available.

## Actions needed to launch

1. In repository **Settings → Pages**, set **Build and deployment → Source**
   to **GitHub Actions**.
2. Create a data.gov.in API key and add it to repository **Settings → Secrets
   and variables → Actions** as `BREATHSEE_DATA_GOV_API_KEY`. The workflow tried
   to read the public API link from the official catalog, but that lookup failed
   in run 2. The key must be stored as a GitHub secret, not committed in a file.
3. Run **Actions → Refresh BreathSee data and deploy app → Run workflow**.
   The site URL will be `https://shauryagoyal1943-ops.github.io/BreathSafeAQI/`
   after a successful deployment.

GitHub Pages and standard Actions runners are free for this public repository.
The browser geolocation feature requires the hosted HTTPS URL; it works on
desktop and mobile browsers. Users may also install the PWA from a compatible
mobile browser.

## AQI data readiness

The last verified local feed sync was at 11:02 IST on 22 November. It fetched
3,871 source rows, stored 3,608 normalized observations, found 263 rows with no
pollutant average, and found no invalid rows. At the 11:18 IST local check,
there were 578 stations with coordinates and five distinct hourly observation
times. All stations correctly returned `insufficient_data` for overall AQI;
the newest source timestamp was 10:00 IST. Those local observations are not
being served by the public website.

The hosted database currently has no station history because the latest hosted
sync could not obtain an API key. After the secret is configured, the hourly
workflow will begin collecting snapshots. CPCB requires at least 16 hours of
valid data for each included pollutant and at least three eligible pollutants,
including PM10 or PM2.5, before BreathSee reports an overall AQI. In the best
case, the first composite takes at least 16 successful hourly collections;
feed gaps or delayed runs can extend this. BreathSee withholds the overall AQI
until those requirements are met.

## Verification

- Local Python suite: 33 tests passed.
- Browser JavaScript syntax and nearest-station location checks passed.
- Local data sync and API checks passed at the timestamps above.
- Local export contained 578 station files and withheld every unsupported
  overall AQI; a real local station response returned `aqi: null` with
  `insufficient_data`.
- GitHub Actions run 2 passed the test and browser-check steps. It did not
  fetch hosted data or deploy a public site.

The local `data/` folder and credentials are excluded from Git. The workflow
stores station history in GitHub Actions cache, not in the public source files.

