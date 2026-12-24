# BreathSee hourly scheduler

This Cloudflare Worker is an independent hourly timer. At minute 0 of each UTC hour it starts the repository's existing CPCB sync and Pages deployment workflow through GitHub's workflow-dispatch API.

The Worker does not collect or calculate AQI itself. The existing workflow remains responsible for fetching CPCB data, validating freshness, updating the station archive, and deploying the app.

## Deploy

1. Create a Cloudflare Worker named `breathsee-hourly-refresh` and deploy `src/index.js`.
2. Add a Worker secret named `GITHUB_TOKEN`. Use a fine-grained GitHub token limited to `shauryagoyal1943-ops/BreathSafeAQI` with Actions read/write access. Do not put the token in this repository.
3. Add a Cron Trigger: `0 * * * *` (hourly, UTC).
4. Open `/health` on the Worker URL; it should return the scheduler name and workflow link.
5. In Cloudflare, check Cron Trigger events after the next hour. In GitHub, verify a new run appears for the `workflow_dispatch` event and completes successfully.

GitHub Actions still has its own scheduled runs as a fallback. The external timer improves the chance that the refresh starts, but data.gov.in/CPCB availability and GitHub deployment availability still affect whether a new snapshot can be published.
