# BreathSee Phase 4 — Installable mobile app

## Milestone

Phase 4 delivers a mobile-first Progressive Web App (PWA) that is served by the
Phase 3 Python service. It shows an Indian AQI summary, pollutant values and
sub-indices, nearest-station lookup using device location, manual station
search, recent PM2.5 history, freshness state, and an explanation of the
calculation. Location is requested only after the user taps “Use my location”;
coordinates remain in the browser and are used to compare CPCB station
coordinates. The app is installable from supported mobile browsers and can
cache its interface shell for repeat visits. Live AQI still requires a
successful CPCB data sync.

## Run locally on Windows

Double-click `Launch_BreathSee.bat`. It opens the API and hourly CPCB sync in
separate terminal windows, then opens the site in your browser. Keep both
terminals open. The launcher uses the Python 3.11 installation path used on
the development PC. If Python is installed elsewhere, edit `Launch_BreathSee.bat`
to point to that `python.exe`.

For a manual start, from this folder run:

```powershell
python -m breathsee_aqi.api
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). If no station data has
been synchronized, the app displays “No live data” instead of presenting an
illustrative AQI as if it were a current station reading.

The sync can read the public API link from the official data.gov.in resource
catalog automatically. For production, set your own data.gov.in key in the
environment to avoid the shared catalog key's rate limits, then run:

```powershell
$env:BREATHSEE_DATA_GOV_API_KEY = "your-data-gov-in-key"
python -m breathsee_aqi.sync_datagov
python -m breathsee_aqi.api
```

## Install on a phone

For a quick same-network preview, run `python -m breathsee_aqi.api --host 0.0.0.0`
and use the computer's LAN address from the phone. Browser installation and
phone location require a secure context: use HTTPS for a hosted instance
(localhost is treated as secure on the computer). On Android, use the browser's
Install app option. On iOS, open the site in Safari and choose Share → Add to
Home Screen. Offline support caches the interface only; live AQI readings need
a network connection.

The [OGD real-time AQI resource](https://www.data.gov.in/resource/real-time-air-quality-index-various-locations)
is published hourly and does not provide a 24-hour history archive. BreathSee
collects snapshots on each hourly sync and follows CPCB's
[minimum coverage requirements](https://www.airquality.cpcb.gov.in/ccr_docs/How_AQI_Calculated.pdf).
It shows the latest pollutant concentrations
during warm-up but withholds the composite AQI until at least 16 valid hourly
readings are available for three pollutants, including PM10 or PM2.5. CPCB
notes that real-time instrument data can be unreviewed or disrupted
([limitations](https://www.airquality.cpcb.gov.in/ccr_docs/Limitations.pdf));
the app therefore labels the source and update time and does not treat a
location as a direct neighborhood measurement. Start the sync ahead of a public launch and preserve
the `data/breathsee.sqlite3` file when moving to a host if you want to carry the
warm-up history with the deployment.

## Container setup

Set `BREATHSEE_DATA_GOV_API_KEY` in the environment, then run:

```powershell
docker compose up --build -d
```

Compose stores SQLite data in `data/breathsee.sqlite3` and syncs approximately
hourly. The port is loopback-only by default. `compose.yaml` is for local use;
phone location requires HTTPS when hosted.

## Free web and phone launch with public source code

The prepared $0 setup uses a **public GitHub repository**, GitHub Pages for the
static PWA and JSON data, and GitHub Actions for the hourly CPCB sync and
publish. GitHub Pages is available for public repositories on GitHub Free, and
standard Actions runners are free for public repositories. BreathSee exports
about 1,163 files for the current station list. ([Pages setup](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site),
[Actions runners](https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job))

1. Use the public repository [`shauryagoyal1943-ops/BreathSafeAQI`](https://github.com/shauryagoyal1943-ops/BreathSafeAQI)
   with the default branch named `main`. Keep `data/` and `.env` out of Git;
   the included `.gitignore` does this. The public repository exposes the
   source code and sample inputs. Local database files and credentials are not
   included.
2. In the repository, open **Settings → Pages** and set **Build and deployment
   → Source** to **GitHub Actions**. This is a one-time setting required before
   the workflow can publish.
3. Add a data.gov.in API key as the repository Actions secret
   `BREATHSEE_DATA_GOV_API_KEY` (**Settings → Secrets and variables → Actions**).
   The sync also tries the public key link on the official catalog, but that
   lookup failed in the first hosted run. Supplying your own key makes the
   hourly collection reliable. Keep the key in the secret; do not commit it.
   No paid host account is needed.
4. Run **Actions → Refresh BreathSee data and deploy app → Run workflow**. The
   workflow also runs hourly at minute 23 and on pushes to `main`. Its refresh
   job stores CPCB history independently from deployment. It refuses to upload
   an app with zero stations, so a missing feed cannot look like a successful
   empty launch.
5. Open the GitHub Pages URL shown in the successful workflow run. It follows
   the form `https://shauryagoyal1943-ops.github.io/BreathSafeAQI/`. On a phone,
   tap **Use my location**; the browser asks permission, and coordinates stay
   on the device.
6. The hosted history starts empty. Each of at least three pollutants,
   including PM10 or PM2.5, needs its CPCB coverage before a complete AQI can
   appear. Until then BreathSee displays available measurements and withholds
   an unsupported composite. In the best case, an empty deployment needs at
   least 16 hours of successful hourly collection before the first overall AQI
   can be calculated; gaps in the feed can make warm-up take longer.

The app checks the published station files every 15 minutes; the deployment
updates hourly. GitHub may delay scheduled workflows under heavy load
([schedule reliability](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).
The data.gov.in sync tries the public API link from the official catalog when
no `BREATHSEE_DATA_GOV_API_KEY` secret is set. If a sync fails but a previously
cached station history exists, the export can use those readings and labels
their source timestamp and freshness state. If no station history exists, the
workflow stops before publishing. The sync/cache job is separate from the Pages
deploy job, so a Pages setup problem does not prevent successful history from
being saved. No credential is committed to the repository.

## Phase 4 boundaries

- The client is a PWA, not a store-published native Android/iOS package.
- GitHub Pages must be enabled for the repository once. A public deployment has
  not completed yet; see `LAUNCH_STATUS.md` for current blockers.
- The API is read-only and exposes public station measurements. Add edge
  request throttling before expecting broad public traffic; do not add write
  endpoints without access controls.
- The source feed is third-party and can be delayed, unavailable, or incomplete.
- Push notifications, personal health profiles, and official alert integrations
  are not part of this milestone.

## Files

- `app/` — mobile web experience, install manifest, icon and offline shell cache.
- `breathsee_aqi/api.py` — same-origin JSON API and PWA server.
- `Dockerfile`, `compose.yaml` — local container packaging and hourly sync.
- `.github/workflows/refresh-site.yml` — hourly sync, tests and GitHub Pages deploy.
- `breathsee_aqi/export_static.py` — precomputes the JSON API for static hosting.
- `PHASE_3.md` — source, API contract, data handling and AQI eligibility notes.

