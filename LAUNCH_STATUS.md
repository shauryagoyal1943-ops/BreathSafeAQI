# BreathSee launch status

Updated 22 November 2026, 10:17 IST.

## Live data check

The latest official data.gov.in/CPCB sync completed successfully at 10:17 IST.
It fetched 3,864 source rows, stored 3,602 normalized observations, found 262
rows without a pollutant average, and found no invalid rows. The local database
contains 577 stations, all with valid coordinates, and four distinct
observation times: 16:00 and 21:00 IST on 21 November, then 08:00 and 09:00
IST on 22 November. Its newest readings are timestamped 09:00 IST (77 minutes
old at the check); no station had updated within the previous hour. None of
the 577 stations yet has enough pollutant history for an overall CPCB AQI.

This means an overall value such as **80 — Satisfactory** would not be
supported by the current history. The earlier fixed sample value has been
removed. BreathSee displays available pollutant measurements, marks delayed
feed data, and withholds an unsupported overall AQI until a station has enough
eligible hourly readings and at least three eligible pollutants, including
PM10 or PM2.5. A fresh deployment starts without history and must collect
readings before it can calculate a CPCB-style AQI.

## Hosting path prepared

Cloudflare Pages Direct Upload plus GitHub Actions is the prepared $0 path.
The public repository [BreathSafeAQI](https://github.com/shauryagoyal1943-ops/BreathSafeAQI)
has been created and is empty; the project code is ready to publish there.
Actions runs the Python sync, retains SQLite history in its cache, exports
static JSON endpoints, and deploys the site hourly. It uses free standard
runners for a public repository and Pages static assets only, not billed Pages
Functions. See
[Phase 4 hosting instructions](PHASE_4.md#free-web-and-phone-launch-with-public-source-code).

The hosted history starts empty and must build from hourly syncs. Each of at
least three pollutants (including PM10 or PM2.5) needs its CPCB coverage before
the composite can appear. GitHub can delay scheduled workflow runs, and the
upstream feed can also be delayed. A clean hosted history needs at least 16
hourly observations in a 24-hour window for each of three eligible pollutants;
that means at least 16 hours of successful hourly collection after first
deployment in the best case. The app does not promise a valid composite at a
fixed launch time.

The free workflow currently retains cumulative station history in its SQLite
cache. A proposed automatic deletion of observations older than 48 hours was
rejected by automatic review because it would irreversibly remove useful
history, and no deletion was implemented. The database will grow with ongoing
hourly observations, so long-term storage use should be monitored.

## Verification completed

- Python suite: 33 tests passed.
- Browser code: JavaScript syntax checks and nearest-station location checks
  passed.
- The station screen labels readings as CPCB monitor data and notes that local
  neighborhood air may differ; pollutant coverage text no longer implies every
  pollutant has the same 16-hour rule.
- Live sync at 10:17 IST: successful, with no invalid normalized records; the
  feed is currently flagged as delayed because its latest station timestamp
  is 09:00 IST.
- Static export smoke check: 577 station AQI files were generated; none
  contained an unsupported overall AQI. The export contained 1,163 files.
- Local API smoke check: `/healthz` reported 577 stations; the station API
  returned `insufficient_data` instead of inventing an AQI.
- Hosted deployment is not live. A Cloudflare account, API token and repository
  Actions secrets/variable are still needed. Docker is not installed in this
  environment, so a container
  image build has not been run here.
- The local SQLite snapshot is 3.1 MB. The `data/` folder is ignored by Git;
  no app source has been uploaded and the project has not been published.

