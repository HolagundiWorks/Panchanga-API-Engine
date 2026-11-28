# Panchanga API Engine

This open-source engine calculates daily Drigganita Panchanga and publishes app reference data for Madhva Nidhi, Dvija and other consumers. It runs as a Python CLI or a FastAPI service. API calculations and imported app records carry their own provenance and review status.

## Run the HTTP API

Install Python 3.11 and run these commands from a clone of the repository.

```sh
python -m pip install ".[api]"
python -m uvicorn panchanga.api:app
```

Open `http://127.0.0.1:8000/docs` for interactive documentation.

| Endpoint | Response |
| --- | --- |
| `GET /v1/panchanga` | Sunrise-to-sunrise calculation for a date, coordinates, IANA time zone and ayanamsha |
| `GET /v1/schema` | JSON Schema for a daily record |
| `GET /v1/resources` | All imported app reference resources with provenance |
| `GET /v1/resources/{section}` | One section, such as `institutions`, `festivals`, `lunar-markers`, `terminology` or `references` |
| `GET /v1/resources/festivals/{day}` | Festival labels for an ISO calendar date in the Parabhava dataset |
| `GET /v1/publications` | Imported institution publications with provenance and anomaly reports |
| `GET /v1/publications/{id}/days/{day}` | One published day as a daily record, for example `sringeri_2026_27` |
| `GET /v1/publications/{id}/source` | The publication file as imported, in the format Dvija bundles |
| `GET /v1/institutions` | Institutions with published days in the app day format |
| `GET /v1/institutions/{id}/days/{day}` | One day as the flat record Madhva Nidhi and Dvija read, for example `sringeri_sharada_peetham` |
| `GET /v1/institutions/{id}/days?start=&end=` | Up to 400 days in the app day format |

```sh
curl "http://127.0.0.1:8000/v1/panchanga?day=2026-03-21&latitude=12.9716&longitude=77.5946&timezone=Asia%2FKolkata&ayanamsha=lahiri"
curl "http://127.0.0.1:8000/v1/resources/festivals/2026-03-19"
```

## App resources

- **Madhva Nidhi** supplied the Parabhava 2026–27 festival list for 38 dates, in Kannada, Sanskrit and English, plus the app's Panchanga terminology.
- **Both apps** supplied matching catalogues of 10 institutions and 19 legacy lunar observance markers. The institution IDs match the app settings. The marker catalogue preserves its source order and includes simple app display heuristics.
- **References** point to the upstream publication catalogue, festival index, Panchanga Puja and Sankalpa implementation. Source links are pinned to the imported app revisions.

The festival list is a partial calendar marked `imported_unreviewed`. An absent date means the dataset has no entry for that date. Lunar markers carry `app_heuristic` status. For an institution's observance or ritual timing, consult that institution's publication and rules. Calculated days start as `pending`.

## Imported publications

- **Dvija** supplied the Sringeri Sharada Peetham Parabhava 2026–27 panchanga: 385 Surya Siddhanta days with tithi, nakshatra, yoga and karana ghati values, sunrise, sunset and Kannada names. It is a cross-checked draft extraction, not a verified dataset.
- The engine converts each row into a daily record with the original row attached and lists cycle breaks for review. The first check found ten misread names, such as chaturthi for chaturdashi on 2026-03-31. They were corrected in Dvija, and the current copy has no breaks.

## Offline Android datasets

Madhva Nidhi and Dvija can bundle reviewed daily records. Build the asset ZIP from a reviewed JSON array with:

```sh
python -m panchanga.cli bundle reviewed.json --output panchanga-assets.zip
```

A bundle needs a named reviewer, source document SHA-256, institution ID and published display values. The Mantralaya ID is `srs_mantralaya`. Extract the ZIP into each app's `src/main/assets` folder and rebuild its APK. Dvija expects one institution per bundle. The engine repo documents the field names and review workflow.

[Source, license and full README](https://github.com/HolagundiWorks/Panchanga-API-Engine)
