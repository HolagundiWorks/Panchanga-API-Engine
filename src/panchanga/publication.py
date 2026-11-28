"""Convert transcribed publications into daily records that `compare` can review.

Each publication row keeps its original values under `source.original`. Normalized
values go under `published` with the calculated field names. Ghati counts are
converted from the printed sunrise with `ghati_end`, so they share its minute
resolution. Nothing here corrects a source value. Breaks in the anga sequence are
reported under `source.sequence_anomalies` for a reviewer.
"""

import hashlib
import json
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from importlib.resources import files
from zoneinfo import ZoneInfo

from .core import FIXED_KARANAS, MOVABLE_KARANAS, describe, ghati_end

TITHI_NAMES = (
    "pratipada", "dvitiya", "tritiya", "chaturthi", "panchami", "shashthi", "saptami",
    "ashtami", "navami", "dashami", "ekadashi", "dvadashi", "trayodashi", "chaturdashi",
)
NAKSHATRA_NAMES = (
    "ashwini", "bharani", "krittika", "rohini", "mrigashira", "ardra", "punarvasu",
    "pushya", "ashlesha", "magha", "purva_phalguni", "uttara_phalguni", "hasta",
    "chitra", "swati", "vishakha", "anuradha", "jyeshtha", "mula", "purva_ashadha",
    "uttara_ashadha", "shravana", "dhanishtha", "shatabhisha", "purva_bhadrapada",
    "uttara_bhadrapada", "revati",
)
YOGA_NAMES = (
    "vishkambha", "priti", "ayushman", "saubhagya", "shobhana", "atiganda", "sukarma",
    "dhriti", "shula", "ganda", "vriddhi", "dhruva", "vyaghata", "harshana", "vajra",
    "siddhi", "vyatipata", "variyan", "parigha", "shiva", "siddha", "sadhya", "shubha",
    "shukla", "brahma", "aindra", "vaidhriti",
)
KARANA_NAMES = {name.lower(): name for name in (*MOVABLE_KARANAS, *FIXED_KARANAS.values())}
CYCLE = {"tithi": 30, "nakshatra": 27, "yoga": 27}
FULL_DAY_GHATI = 60

DVIJA_COMMIT = "26deb51cded363c907dffd1c163c6b7936f35bcd"
DVIJA_BLOB = f"https://github.com/HolagundiWorks/Dvija/blob/{DVIJA_COMMIT}"

PUBLICATIONS = {
    "sringeri_2026_27": {
        "file": "sringeri_panchanga_2026_27.json",
        "institution_id": "sringeri_sharada_peetham",
        "sampradaya": "advaita",
        "timezone": "Asia/Kolkata",
        "method": "surya_siddhanta",
        "document": "2026-27_Paraabhava_Kannada_Panchanga.pdf",
        "imported_from": f"{DVIJA_BLOB}/dvija/src/main/assets/panchanga/sringeri_panchanga_2026_27.json",
        "audit": f"{DVIJA_BLOB}/docs/data/PANCHANGA_AUDIT_2026_27.md",
    },
}


def tithi_index(name: str, paksha: str) -> int:
    """Return the 1-30 tithi index for a name and the paksha it falls in."""
    if name == "purnima":
        return 15
    if name == "amavasya":
        return 30
    offset = 0 if paksha == "shukla" else 15 if paksha == "krishna" else None
    if offset is None or name not in TITHI_NAMES:
        raise ValueError(f"Unknown tithi {name!r} in paksha {paksha!r}")
    return TITHI_NAMES.index(name) + 1 + offset


def _index(field: str, name: str) -> int:
    names = NAKSHATRA_NAMES if field == "nakshatra" else YOGA_NAMES
    if name not in names:
        raise ValueError(f"Unknown {field} {name!r}")
    return names.index(name) + 1


def _tithi_indices(row: dict) -> list[int]:
    # The row paksha is printed per page; a full or new moon inside the row changes it.
    paksha = row["paksha"]
    indices = []
    for item in row["tithi"]:
        indices.append(tithi_index(item["name"], paksha))
        if item["name"] == "amavasya":
            paksha = "shukla"
        elif item["name"] == "purnima":
            paksha = "krishna"
    return indices


def _local(day: date, clock: str | None, zone: ZoneInfo) -> datetime | None:
    if not clock:
        return None
    return datetime.combine(day, time.fromisoformat(clock), zone)


def _entries(row: dict, field: str) -> list[tuple[dict, int | None]]:
    """Return (item, index) pairs; an unnamed item has index None."""
    if field == "tithi":
        return list(zip(row["tithi"], _tithi_indices(row)))
    items = row[field] if field == "nakshatra" else [row[field]] if row.get(field) else []
    return [(item, _index(field, item["name"]) if item.get("name") else None) for item in items]


def sequence_anomalies(data: dict) -> dict[str, list[dict]]:
    """Report each anga name that does not follow the previous one in the cycle.

    A value printed with 60 ghati lasts the whole day and may repeat on the next row.
    Every other listed value must advance the cycle by exactly one step. Rows list a
    single yoga, so a yoga that starts and ends within one day can be skipped.
    """
    found: dict[str, list[dict]] = {}
    for field, count in CYCLE.items():
        allowed = {1, 2} if field == "yoga" else {1}
        previous = None
        carried = False
        for row in data["days"]:
            for item, index in _entries(row, field):
                if index is None:
                    previous = None
                    continue
                if previous is not None:
                    step = (index - previous) % count
                    if step not in allowed and not (step == 0 and carried):
                        found.setdefault(row["date"], []).append({
                            "field": field, "name": item["name"], "index": index,
                            "previous_index": previous, "step": step,
                        })
                previous, carried = index, item["ghati"] >= FULL_DAY_GHATI
    return found


def _transitions(field, entries, sunrise, next_sunrise):
    result = []
    count = CYCLE[field]
    for item, index in entries:
        if index is None or item["ghati"] >= FULL_DAY_GHATI:
            continue
        at = ghati_end(sunrise, item["ghati"], item["vighati"])
        if next_sunrise is not None and at >= next_sunrise:
            continue
        result.append({
            "at": at.isoformat(timespec="milliseconds"),
            "enters": describe(field, index % count),
        })
    return result


def to_daily_records(data: dict, meta: dict, asset_sha256: str | None = None) -> list[dict]:
    """Normalize a Dvija-format publication into schema 1.0.0 daily records."""
    zone = ZoneInfo(meta["timezone"])
    rows = data["days"]
    anomalies = sequence_anomalies(data)
    sunrises = {row["date"]: _local(date.fromisoformat(row["date"]), row.get("sunrise"), zone)
                for row in rows}
    records = []
    for row in rows:
        day = date.fromisoformat(row["date"])
        if day.strftime("%A") != row["weekday"]:
            raise ValueError(f"Weekday does not match the date on {row['date']}")
        sunrise = sunrises[row["date"]]
        next_sunrise = sunrises.get((day + timedelta(days=1)).isoformat())
        published = {"vara": row["weekday"]}
        if sunrise is not None:
            published["sunrise"] = sunrise.isoformat(timespec="milliseconds")
        sunset = _local(day, row.get("sunset"), zone)
        if sunset is not None:
            published["sunset"] = sunset.isoformat(timespec="milliseconds")
        if next_sunrise is not None:
            published["next_sunrise"] = next_sunrise.isoformat(timespec="milliseconds")

        entries = {field: _entries(row, field) for field in CYCLE}
        at_sunrise = {}
        for field, items in entries.items():
            if items and items[0][1] is not None:
                at_sunrise[field] = describe(field, items[0][1] - 1)
        karana = KARANA_NAMES.get((row.get("karana") or {}).get("name") or "")
        if karana:
            at_sunrise["karana"] = {"name": karana}
        if at_sunrise:
            published["at_sunrise"] = at_sunrise
        if sunrise is not None:
            # The source lists one of the day's karana ends, so karana transitions are omitted.
            published["transitions"] = {
                field: _transitions(field, items, sunrise, next_sunrise)
                for field, items in entries.items()
            }

        display = {
            "samvatsara": data.get("samvatsara_kn"),
            "masa": row.get("masa_kn"),
            "paksha": row.get("paksha_kn"),
            "tithi": (row["tithi"][0].get("name_kn") if row["tithi"] else None),
            "nakshatra": (row["nakshatra"][0].get("name_kn") if row["nakshatra"] else None),
            "yoga": (row.get("yoga") or {}).get("name_kn"),
            "karana": (row.get("karana") or {}).get("name_kn"),
        }
        published["display"] = {key: value for key, value in display.items() if value}

        records.append({
            "schema_version": "1.0.0",
            "date": row["date"],
            "institution_id": meta["institution_id"],
            "sampradaya": meta["sampradaya"],
            "calculation_profile": {
                "method": meta["method"],
                "ayanamsha": None,
                "latitude": None,
                "longitude": None,
                "timezone": meta["timezone"],
                "day_boundary": "sunrise",
            },
            "source": {
                "publisher": data["publisher"],
                "publisher_kn": data.get("publisher_kn"),
                "samvatsara": data["samvatsara"],
                "document": meta["document"],
                "document_sha256": None,
                "page": row["source_page"],
                "dataset_status": data["status"],
                "imported_from": meta["imported_from"],
                "asset_sha256": asset_sha256,
                "review_required": row["review_required"],
                "sequence_anomalies": anomalies.get(row["date"], []),
                "original": row,
            },
            "published": published,
            "calculated": None,
            "verification": {"status": "pending", "discrepancies": [], "reviewed_by": None},
        })
    return records


def source_bytes(publication_id: str) -> bytes:
    """Return the publication file exactly as imported, in the Dvija asset format."""
    meta = PUBLICATIONS.get(publication_id)
    if meta is None:
        raise KeyError(publication_id)
    return files("panchanga").joinpath("publications", meta["file"]).read_bytes()


@lru_cache(maxsize=None)
def _load(publication_id: str) -> tuple[dict, str]:
    raw = source_bytes(publication_id)
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


def summary(publication_id: str) -> dict:
    """Return the publication metadata, notes and anomaly report without daily rows."""
    data, checksum = _load(publication_id)
    meta = PUBLICATIONS[publication_id]
    anomalies = sequence_anomalies(data)
    return {
        "id": publication_id,
        "institution_id": meta["institution_id"],
        "sampradaya": meta["sampradaya"],
        "publisher": data["publisher"],
        "publisher_kn": data.get("publisher_kn"),
        "samvatsara": data["samvatsara"],
        "samvatsara_kn": data.get("samvatsara_kn"),
        "calculation_method": meta["method"],
        "language": data.get("language"),
        "dataset_status": data["status"],
        "start": data["days"][0]["date"],
        "end": data["days"][-1]["date"],
        "days": len(data["days"]),
        "imported_from": meta["imported_from"],
        "audit": meta["audit"],
        "asset_sha256": checksum,
        "notes": data.get("notes", []),
        "sequence_anomalies": [
            {"date": day, **item} for day, items in sorted(anomalies.items()) for item in items
        ],
    }


@lru_cache(maxsize=None)
def records(publication_id: str) -> tuple[dict, ...]:
    data, checksum = _load(publication_id)
    return tuple(to_daily_records(data, PUBLICATIONS[publication_id], checksum))


def record(publication_id: str, day: date) -> dict | None:
    return next((item for item in records(publication_id) if item["date"] == day.isoformat()), None)
