"""Backend-independent calendar elements and sunrise-relative durations."""

from datetime import UTC, datetime, timedelta
from math import floor, isfinite

SEGMENTS = {
    "tithi": 30,
    "nakshatra": 27,
    "yoga": 27,
    "karana": 60,
    "nakshatra_pada": 108,
}
MOVABLE_KARANAS = ("Bava", "Balava", "Kaulava", "Taitila", "Garaja", "Vanija", "Vishti")
FIXED_KARANAS = {0: "Kimstughna", 57: "Shakuni", 58: "Chatushpada", 59: "Naga"}


def karana_name(index: int) -> str:
    if type(index) is not int or not 0 <= index < 60:
        raise ValueError("Karana index must be an integer from 0 to 59")
    if index in FIXED_KARANAS:
        return FIXED_KARANAS[index]
    return MOVABLE_KARANAS[(index - 1) % 7]


def angles(sun: float, moon: float) -> dict[str, float]:
    if not all(isfinite(value) for value in (sun, moon)):
        raise ValueError("Longitudes must be finite")
    elongation = (moon - sun) % 360
    return {
        "tithi": elongation,
        "nakshatra": moon % 360,
        "yoga": (moon + sun) % 360,
        "karana": elongation,
        "nakshatra_pada": moon % 360,
    }


def describe(field: str, index: int) -> dict:
    if field == "karana":
        return {"index": index, "name": karana_name(index)}
    if field == "nakshatra_pada":
        return {"index": index + 1, "nakshatra": index // 4 + 1, "pada": index % 4 + 1}
    if field == "tithi":
        return {"index": index + 1, "paksha": "Shukla" if index < 15 else "Krishna"}
    return {"index": index + 1}


def segment_index(angle: float, count: int) -> int:
    # Multiplication can round an angle just below 360 to the segment count.
    return min(floor(angle * count / 360), count - 1)


def elements(sun: float, moon: float) -> dict:
    return {
        field: describe(field, segment_index(angle, SEGMENTS[field]))
        for field, angle in angles(sun, moon).items()
    }


def ghati_end(sunrise: datetime, ghati: int, vighati: int) -> datetime:
    if sunrise.utcoffset() is None:
        raise ValueError("Sunrise must carry a time zone")
    if type(ghati) is not int or type(vighati) is not int or ghati < 0 or not 0 <= vighati < 60:
        raise ValueError("Use nonnegative ghati and vighati from 0 to 59")
    duration = timedelta(seconds=ghati * 1440 + vighati * 24)
    return (sunrise.astimezone(UTC) + duration).astimezone(sunrise.tzinfo)
