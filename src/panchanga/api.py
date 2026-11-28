"""Public HTTP interface for self-hosted Panchanga calculations."""

from datetime import date
from importlib.resources import files
from typing import Annotated, Literal
from zoneinfo import ZoneInfoNotFoundError

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from . import __version__
from .daily import Place, calculate_day
from .drik import SwissDrik

app = FastAPI(
    title="Panchanga API Engine",
    version=__version__,
    description="Sunrise-to-sunrise Drigganita calculations with explicit location and ayanamsha.",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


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
