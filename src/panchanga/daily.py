"""Calculate a local Panchanga day with a swappable Ganita backend."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from math import floor
from typing import Protocol
from zoneinfo import ZoneInfo

from . import __version__
from .core import SEGMENTS, angles, describe, elements

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SAMPLE_STEP = timedelta(minutes=30)
PRECISION = timedelta(milliseconds=100)


@dataclass(frozen=True)
class Place:
    latitude: float
    longitude: float
    timezone: str

    def __post_init__(self):
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValueError("Latitude and longitude must be within geographic bounds")
        ZoneInfo(self.timezone)


class Ganita(Protocol):
    """Provide UTC events and sidereal longitudes with increasing anga angles."""

    profile: dict

    def longitudes(self, moment: datetime) -> tuple[float, float]: ...
    def solar_event(self, after: datetime, place: Place, *, rising: bool) -> datetime | None: ...


def _solar_event(day: date, place: Place, ganita: Ganita, *, rising: bool) -> datetime:
    zone = ZoneInfo(place.timezone)
    midnight = datetime.combine(day, time.min, zone).astimezone(UTC)
    event = ganita.solar_event(midnight, place, rising=rising)
    label = "sunrise" if rising else "sunset"
    if event is None or event.astimezone(zone).date() != day:
        raise ValueError(f"No local {label} on {day} at this location")
    return event.astimezone(UTC)


def _advance(start_angle: float, end_angle: float) -> float:
    return (end_angle - start_angle + 180) % 360 - 180


def _crossing(angle_at, left, right, left_angle, remaining):
    while right - left > PRECISION:
        mid = left + (right - left) / 2
        angle = angle_at(mid)
        advanced = _advance(left_angle, angle)
        if advanced >= remaining:
            right = mid
        else:
            left, left_angle = mid, angle
            remaining -= advanced
    return right


def _transitions(field, start, end, angle_at, zone):
    count = SEGMENTS[field]
    left = start
    left_angle = angle_at(left)
    unwrapped = left_angle
    transitions = []
    while left < end:
        right = min(left + SAMPLE_STEP, end)
        right_angle = angle_at(right)
        advanced = _advance(left_angle, right_angle)
        if advanced < 0:
            raise ValueError(f"Ganita backend returned decreasing {field} angles")
        stop = unwrapped + advanced
        first = floor(unwrapped * count / 360) + 1
        last = floor(stop * count / 360)
        for boundary in range(first, last + 1):
            remaining = boundary * 360 / count - unwrapped
            event = _crossing(angle_at, left, right, left_angle, remaining)
            if event < end:
                transitions.append({
                    "at": event.astimezone(zone).isoformat(timespec="milliseconds"),
                    "enters": describe(field, boundary % count),
                })
        left, left_angle, unwrapped = right, right_angle, stop
    return transitions


def calculate_day(day: date, place: Place, ganita: Ganita) -> dict:
    zone = ZoneInfo(place.timezone)
    sunrise = _solar_event(day, place, ganita, rising=True)
    sunset = _solar_event(day, place, ganita, rising=False)
    next_sunrise = _solar_event(day + timedelta(days=1), place, ganita, rising=True)
    if not sunrise < sunset < next_sunrise:
        raise ValueError(f"Solar events are out of order on {day}")

    @lru_cache(maxsize=None)
    def angles_at(moment):
        return angles(*ganita.longitudes(moment))

    sun, moon = ganita.longitudes(sunrise)
    return {
        "schema_version": "1.0.0",
        "date": day.isoformat(),
        "institution_id": None,
        "sampradaya": None,
        "calculation_profile": {
            **ganita.profile,
            "latitude": place.latitude,
            "longitude": place.longitude,
            "timezone": place.timezone,
            "day_boundary": "sunrise",
        },
        "source": None,
        "published": None,
        "calculated": {
            "engine_version": __version__,
            "vara": WEEKDAYS[day.weekday()],
            "sunrise": sunrise.astimezone(zone).isoformat(timespec="milliseconds"),
            "sunset": sunset.astimezone(zone).isoformat(timespec="milliseconds"),
            "next_sunrise": next_sunrise.astimezone(zone).isoformat(timespec="milliseconds"),
            "sun_longitude": sun,
            "moon_longitude": moon,
            "at_sunrise": elements(sun, moon),
            "transitions": {
                field: _transitions(field, sunrise, next_sunrise, lambda dt: angles_at(dt)[field], zone)
                for field in SEGMENTS
            },
        },
        "verification": {"status": "pending", "discrepancies": [], "reviewed_by": None},
    }
