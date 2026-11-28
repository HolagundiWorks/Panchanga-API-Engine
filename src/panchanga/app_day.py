"""Serve published days in the flat format the Madhva Nidhi and Dvija apps read.

Madhva Nidhi stores a day as uppercase English tokens (`PanchangaStore.PanchangaDay`).
The tokens here reuse the app spellings imported under `terminology`, so a value
from this API matches one the app computes itself. Each value is the one in
effect at the published sunrise. Ayana and ritu are not printed in the
publication: ritu follows the lunar masa and ayana follows the sidereal sun at
sunrise; both are listed under `derived`.
"""

import json
from datetime import date, datetime
from functools import lru_cache
from importlib.resources import files

from . import publication

INSTITUTIONS = {
    "sringeri_sharada_peetham": {
        "name": "Sringeri Sharada Peetham",
        "name_kn": "ಶ್ರೀ ಶೃಂಗೇರಿ ಶಾರದಾ ಪೀಠ",
        "publication_id": "sringeri_2026_27",
        "source_label": "SRINGERI SHARADA PEETHAM",
    },
}
RITU_BY_MASA = {
    "chaitra": "VASANTA", "vaishakha": "VASANTA",
    "jyeshtha": "GRISHMA", "ashadha": "GRISHMA",
    "shravana": "VARSHA", "bhadrapada": "VARSHA",
    "ashwayuja": "SHARAD", "kartika": "SHARAD",
    "margashirsha": "HEMANTA", "pausha": "HEMANTA",
    "magha": "SHISHIRA", "phalguna": "SHISHIRA",
}
MASA_ORDER = tuple(RITU_BY_MASA)
KARANA_TOKENS = {
    "Bava": "BAVA", "Balava": "BALAVA", "Kaulava": "KAULAVA", "Taitila": "TAITILA",
    "Garaja": "GARA", "Vanija": "VANIJA", "Vishti": "VISHTI", "Shakuni": "SHAKUNI",
    "Chatushpada": "CHATUSHPADA", "Naga": "NAGA", "Kimstughna": "KIMSTUGHNA",
}
FIELDS = ("samvatsara", "ayana", "ritu", "masa", "paksha", "tithi",
          "vara", "nakshatra", "yoga", "karana")


@lru_cache(maxsize=1)
def _labels() -> dict:
    path = files("panchanga").joinpath("app_resources.json")
    return json.loads(path.read_text(encoding="utf-8"))["terminology"]["labels"]


def _masa(name: str) -> str:
    adhika = name.startswith("adhika_")
    base = name.removeprefix("adhika_")
    token = _labels()["masa"][MASA_ORDER.index(base)]
    return f"ADHIKA {token}" if adhika else token


def _samvatsara(name: str) -> str:
    wanted = name.upper().replace("AA", "A")
    if wanted not in _labels()["samvatsara"]:
        raise ValueError(f"Unknown samvatsara {name!r}")
    return wanted


@lru_cache(maxsize=None)
def _ayana(sunrise: str) -> str:
    from .drik import SwissDrik

    sun, _ = SwissDrik("lahiri").longitudes(datetime.fromisoformat(sunrise))
    # Uttarayana runs from Makara sankranti (270°) to Karka sankranti (90°).
    return "UTTARAYANA" if sun >= 270 or sun < 90 else "DAKSHINAYANA"


def app_day(record: dict, institution_id: str) -> dict | None:
    """Return the app's flat day for a daily record, or None without a sunrise tithi."""
    labels = _labels()
    published = record["published"]
    at_sunrise = published.get("at_sunrise", {})
    tithi = at_sunrise.get("tithi")
    if tithi is None or "sunrise" not in published:
        return None
    original = record["source"]["original"]
    shukla = tithi["paksha"] == "Shukla"
    position = (tithi["index"] - 1) % 15
    tokens = {
        "samvatsara": _samvatsara(record["source"]["samvatsara"]),
        "ayana": _ayana(published["sunrise"]),
        "ritu": RITU_BY_MASA[original["masa"].removeprefix("adhika_")],
        "masa": _masa(original["masa"]),
        "paksha": "SHUKLA" if shukla else "KRISHNA",
        "tithi": labels["shukla_tithi" if shukla else "krishna_tithi"][position],
        "vara": published["vara"].upper(),
        "nakshatra": (labels["nakshatra"][at_sunrise["nakshatra"]["index"] - 1]
                      if "nakshatra" in at_sunrise else ""),
        "yoga": labels["yoga"][at_sunrise["yoga"]["index"] - 1] if "yoga" in at_sunrise else "",
        "karana": KARANA_TOKENS.get(at_sunrise.get("karana", {}).get("name"), ""),
    }
    meta = INSTITUTIONS[institution_id]
    return {
        "date": record["date"],
        **tokens,
        "source": meta["source_label"],
        "institution_id": institution_id,
        "publication_id": meta["publication_id"],
        "verification_status": record["verification"]["status"],
        "dataset_status": record["source"]["dataset_status"],
        "derived": ["ayana", "ritu"],
        "sunrise": published["sunrise"],
        "sunset": published.get("sunset"),
        "display_kn": published.get("display", {}),
    }


def institutions() -> list[dict]:
    result = []
    for key, meta in INSTITUTIONS.items():
        summary = publication.summary(meta["publication_id"])
        result.append({
            "id": key,
            "name": meta["name"],
            "name_kn": meta["name_kn"],
            "publication_id": meta["publication_id"],
            "calculation_method": summary["calculation_method"],
            "start": summary["start"],
            "end": summary["end"],
            "dataset_status": summary["dataset_status"],
        })
    return result


def day(institution_id: str, when: date) -> dict | None:
    meta = INSTITUTIONS[institution_id]
    record = publication.record(meta["publication_id"], when)
    return app_day(record, institution_id) if record else None


def days(institution_id: str, start: date, end: date) -> list[dict]:
    meta = INSTITUTIONS[institution_id]
    first, last = start.isoformat(), end.isoformat()
    selected = (item for item in publication.records(meta["publication_id"])
                if first <= item["date"] <= last)
    return [value for item in selected if (value := app_day(item, institution_id))]
