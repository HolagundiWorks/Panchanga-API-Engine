# Panchanga API Engine

Independent Python tool for generating Panchanga JSON for Madhva Nidhi, Dvija and other consumers. The Android apps can bundle datasets and read them offline. The engine provides a CLI, an HTTP API and a versioned file format.

## Run locally

Use Python 3.11 on Windows for the prebuilt PySwissEph wheel. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[api,test]"
.\.venv\Scripts\python.exe -m panchanga.cli calculate --start 2026-03-21 --end 2026-03-23 --latitude 12.9716 --longitude 77.5946 --timezone Asia/Kolkata --ayanamsha lahiri --output bengaluru.json
.\.venv\Scripts\python.exe -m panchanga.cli schema --output daily.schema.json
.\.venv\Scripts\python.exe -m pytest
```

Dates are inclusive. Each record covers local sunrise through the following sunrise, with the opening values and a timestamp for each subsequent anga transition. Times include the local UTC offset. The backend uses geocentric sidereal longitude and the bundled Swiss Ephemeris Moshier model. The default solar event convention uses the apparent upper limb, standard pressure, 15°C and sea-level elevation. A geometric-center convention is also available. Timestamps are numerically resolved to 100 ms within the chosen astronomical model.

## HTTP API

Install the `api` extra and run Uvicorn. The API accepts IANA time zones and explicit coordinates.

```powershell
.\.venv\Scripts\python.exe -m uvicorn panchanga.api:app
curl.exe "http://127.0.0.1:8000/v1/panchanga?day=2026-03-21&latitude=12.9716&longitude=77.5946&timezone=Asia%2FKolkata&ayanamsha=lahiri"
```

Interactive OpenAPI documentation is available at `/docs`. Fetch the daily record schema at `/v1/schema`. The HTTP calculation endpoint returns a single record. The CLI emits a JSON array for a date range.

## Deploy

The `Dockerfile` builds the HTTP API image and listens on `$PORT` (default 8000). `render.yaml` describes a Render web service that builds from `main`, redeploys on each push and checks `/healthz`. Set the deployed HTTPS address in the apps: `MADHVANIDHI_PANCHANGA_API_URL` for Madhva Nidhi and `panchangaApiBaseUrl` (or `PANCHANGA_API_BASE_URL`) for Dvija.

## Imported app resources

`GET /v1/resources` returns the imported application catalogues and their pinned source references. Use `GET /v1/resources/{section}` for `institutions`, `festivals`, `lunar-markers`, `terminology` or `references`. Use `GET /v1/resources/festivals/{day}` with an ISO date for the labels in Kannada, Sanskrit and English.

Madhva Nidhi contributes the Parabhava festival labels and terminology. Madhva Nidhi and Dvija share the institution directory and lunar observance markers. The festival catalogue covers 38 app-listed dates and has `imported_unreviewed` status. The markers have `app_heuristic` status, preserve the order in the original apps, and serve as reference material without determining observance dates. The primary publication and devotional resources are linked to their upstream entries.

## Imported publications

Dvija bundles the Sringeri Sharada Peetham Parabhava 2026–27 Kannada panchanga (Surya Siddhanta, 385 days from 2026-03-19 to 2027-04-07). The engine carries a byte-identical copy at `src/panchanga/publications/`, pinned to the Dvija revision it came from, and converts each row into a daily record. Its status is `draft_extraction_cross_checked`, and every record starts as `pending`.

`GET /v1/publications` lists the imported publications. `GET /v1/publications/sringeri_2026_27` returns the import notes and an anga sequence report. `GET /v1/publications/sringeri_2026_27/days/{day}` returns one record. `GET /v1/publications/sringeri_2026_27/source` returns the file exactly as imported, in the format Dvija bundles, with its SHA-256 in `X-Asset-SHA256`. Use the CLI to export the whole year for `compare`:

```powershell
.\.venv\Scripts\python.exe -m panchanga.cli publication sringeri_2026_27 --output sringeri.json
```

Each record keeps the original row under `source.original`. Ghati values are converted from the printed sunrise, so times have minute resolution. The publication gives one karana per day, so karana transitions are left out. Coordinates and the PDF checksum are unknown, so `compare` reports a profile difference until a reviewer supplies them. Sequence anomalies are tithi, nakshatra or yoga names that break the cycle, such as a chaturthi between trayodashi and purnima. The converter reports them and does not change source values. The first check found ten such names, which were corrected in Dvija and confirmed against a Drik calculation; the current copy has none.

### Institution days for the apps

Madhva Nidhi and Dvija can read published days in their own day format. `GET /v1/institutions` lists the institutions served. `GET /v1/institutions/sringeri_sharada_peetham/days/{day}` returns one day, and `GET /v1/institutions/sringeri_sharada_peetham/days?start=2026-03-19&end=2026-04-18` returns up to 400 days for caching.

The day carries `samvatsara`, `ayana`, `ritu`, `masa`, `paksha`, `tithi`, `vara`, `nakshatra`, `yoga`, `karana` and `source` as uppercase tokens spelled as in Madhva Nidhi's `PanchangaStore`, so its `parseJson` reads the response unchanged. Values are those in effect at the published sunrise. The publication prints no ayana or ritu: ritu follows the lunar masa and ayana follows the sidereal sun at sunrise, and both are listed under `derived`. A date with no published tithi returns 404, so the app can fall back to its own calculation. Responses also give `verification_status`, the sunrise and sunset, and the Kannada display strings.

See the [Panchanga API wiki](https://github.com/HolagundiWorks/Panchanga-API-Engine/wiki) or its [source](docs/Home.md) for route examples.

## Import and review

The daily schema describes each element in the exported JSON array. App consumers should key records by date and calculation profile, and check the verification status before presenting them as verified. Calculation-only exports start as pending. They do not provide institution-specific observances.

Transcribe and normalize a publication into the same envelope. Include the source document SHA-256, page, original text and the institution's calculation profile. Place normalized values under `published` using the calculated field names and encode time values with UTC offsets. For sunrise-relative notation, `panchanga.core.ghati_end` converts integer ghati and vighati to an offset-aware timestamp.

```powershell
.\.venv\Scripts\python.exe -m panchanga.cli compare published.json bengaluru.json --tolerance-seconds 60 --output review.json
```

The comparison preserves source data and both profiles, reports missing dates, and checks profile compatibility before comparing values. A match describes the supplied fields only. Human approval, independent ephemeris validation, PDF extraction, Siddhanta calculations and sourced Nirnaya packs remain future milestones.

The engine is licensed under [AGPL-3.0](LICENSE). The Drigganita adapter uses [PySwissEph](https://github.com/astrorigin/pyswisseph) under the open-source licensing option for [Swiss Ephemeris](https://www.astro.com/swisseph/swephprg.htm).

## Android dataset distribution

After review, publish the asset ZIP through a GitHub release. The bundle command requires a named reviewer, a source document SHA-256 and complete source display strings. Put those strings in `published.display` using the keys `samvatsara`, `ayana`, `ritu`, `masa`, `paksha`, `tithi`, `vara`, `nakshatra`, `yoga` and `karana`. The institution ID must match the app's configured ID, for example `srs_mantralaya` for the Mantralaya selection in Madhva Nidhi.

```powershell
.\.venv\Scripts\python.exe -m panchanga.cli bundle reviewed.json --output panchanga-assets.zip
Expand-Archive panchanga-assets.zip ..\Dvija\dvija\src\main\assets -Force
Expand-Archive panchanga-assets.zip ..\MadhvaNidhi\app\src\main\assets -Force
```

Use a release containing a single selected institution for Dvija. Madhva Nidhi selects data using its existing institution setting. Rebuild each APK to include the new data. The ZIP preserves the versioned daily envelope and is read directly from the app's assets.
