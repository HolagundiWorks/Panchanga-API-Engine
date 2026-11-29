"""Public HTTP interface for self-hosted Panchanga calculations."""

import json
from datetime import date
from functools import lru_cache
from importlib.resources import files
from typing import Annotated, Literal
from zoneinfo import ZoneInfoNotFoundError

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from . import __version__
from .daily import Place, calculate_day
from .drik import SwissDrik
from . import app_day, publication

app = FastAPI(
    title="Panchanga API Engine",
    version=__version__,
    description="Sunrise-to-sunrise Drigganita calculations with explicit location and ayanamsha.",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


@app.get("/healthz", include_in_schema=False)
def health() -> dict:
    """Liveness check for the hosting platform."""
    return {"status": "ok", "version": __version__}


@app.get("/v1/panchanga")
def daily_panchanga(
    day: date,
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    timezone: Annotated[str, Query(min_length=1, max_length=100)],
    ayanamsha: Literal["lahiri", "raman", "krishnamurti"],
    solar_horizon: Literal["apparent_upper_limb", "geometric_center"] = "apparent_upper_limb",
) -> dict:
    """Return one calculated daily record. Verification starts in pending status."""
    try:
        if not 1 <= day.year < 3000:
            raise ValueError("The HTTP API supports Gregorian years 1 through 2999")
        return calculate_day(day, Place(latitude, longitude, timezone),
                             SwissDrik(ayanamsha, solar_horizon=solar_horizon))
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(422, "Use an IANA time zone such as Asia/Kolkata") from exc
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/v1/schema")
def daily_schema() -> Response:
    """Return the JSON Schema used by the API and Android dataset releases."""
    schema = files("panchanga").joinpath("daily.schema.json").read_bytes()
    return Response(schema, media_type="application/schema+json")


@lru_cache(maxsize=1)
def _app_resources() -> dict:
    path = files("panchanga").joinpath("app_resources.json")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/v1/resources")
def app_resources() -> dict:
    """Return the app reference catalogues with import status and sources."""
    return _app_resources()


@app.get("/v1/resources/{section}")
def app_resource(
    section: Literal["institutions", "festivals", "lunar-markers", "terminology", "references"],
) -> dict:
    """Return one reference resource section."""
    resources = _app_resources()
    return {
        "schema_version": resources["schema_version"],
        "section": section,
        "data": resources[section.replace("-", "_")],
    }


@app.get("/v1/resources/festivals/{day}")
def app_festival_day(day: date) -> dict:
    """Return the labels published in the app for a single Parabhava festival date."""
    resources = _app_resources()
    festivals = resources["festivals"]
    labels = festivals["days"].get(day.isoformat())
    if labels is None:
        raise HTTPException(404, "No festival entry for this date in the Parabhava dataset")
    return {
        "schema_version": resources["schema_version"],
        "date": day.isoformat(),
        "dataset_id": festivals["id"],
        "verification_status": festivals["verification_status"],
        "source": festivals["source"],
        "labels": labels,
    }


PublicationId = Literal[tuple(publication.PUBLICATIONS)]


@app.get("/v1/publications")
def publications() -> dict:
    """List the imported institution publications with provenance and review status."""
    return {"publications": [publication.summary(key) for key in publication.PUBLICATIONS]}


@app.get("/v1/publications/{publication_id}/source")
def publication_source(publication_id: PublicationId) -> Response:
    """Return the publication file as imported, in the format Dvija bundles and reads."""
    raw = publication.source_bytes(publication_id)
    checksum = publication.summary(publication_id)["asset_sha256"]
    return Response(raw, media_type="application/json",
                    headers={"ETag": f'"{checksum}"', "X-Asset-SHA256": checksum})


@app.get("/v1/publications/{publication_id}")
def publication_summary(publication_id: PublicationId) -> dict:
    """Return one publication's metadata, import notes and sequence anomalies."""
    return publication.summary(publication_id)


@app.get("/v1/publications/{publication_id}/days/{day}")
def publication_day(publication_id: PublicationId, day: date) -> dict:
    """Return one published day as a daily record, ready for `panchanga compare`."""
    record = publication.record(publication_id, day)
    if record is None:
        raise HTTPException(404, "No row for this date in the publication")
    return record


InstitutionId = Literal[tuple(app_day.INSTITUTIONS)]
MAX_RANGE_DAYS = 400


@app.get("/v1/institutions")
def institutions() -> dict:
    """List institutions whose published Panchanga the API serves in the app day format."""
    return {"institutions": app_day.institutions()}


@app.get("/v1/institutions/{institution_id}/days")
def institution_days(institution_id: InstitutionId, start: date, end: date) -> dict:
    """Return published days from start to end, inclusive, in the app day format."""
    if end < start or (end - start).days >= MAX_RANGE_DAYS:
        raise HTTPException(422, f"Use an end on or after start, at most {MAX_RANGE_DAYS} days")
    return {"institution_id": institution_id, "days": app_day.days(institution_id, start, end)}


@app.get("/v1/institutions/{institution_id}/days/{day}")
def institution_day(institution_id: InstitutionId, day: date) -> dict:
    """Return one published day as the flat record Madhva Nidhi and Dvija read."""
    value = app_day.day(institution_id, day)
    if value is None:
        raise HTTPException(404, "No published day with a sunrise tithi for this date")
    return value
