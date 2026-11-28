"""Compare transcribed source records while retaining independent provenance."""

from copy import deepcopy
from datetime import date

PROFILE_FIELDS = {
    "method": "V007", "ayanamsha": "V005", "latitude": "V006",
    "longitude": "V006", "timezone": "V006", "day_boundary": "V004",
    "solar_horizon": "V007", "elevation_m": "V006",
}


def _records_by_date(records):
    result = {}
    for record in records:
        day = record["date"]
        if date.fromisoformat(day).isoformat() != day or day in result:
            raise ValueError(f"Noncanonical or duplicate date: {day}")
        result[day] = record
    return result


def _difference(code, field, source, calculated):
    return {"code": code, "field": field, "published": source, "calculated": calculated}


def compare(published_records, calculated_records, tolerance_seconds=60):
    if tolerance_seconds < 0:
        raise ValueError("Time tolerance must be nonnegative")
    published = _records_by_date(published_records)
    calculated = _records_by_date(calculated_records)
    output = []
    for day in sorted(published.keys() | calculated.keys()):
        source, computed = published.get(day), calculated.get(day)
        record = deepcopy(source if source is not None else computed)
        record["calculated"] = deepcopy(computed["calculated"]) if computed else None
        record["calculated_profile"] = deepcopy(computed["calculation_profile"]) if computed else None
        differences = []
        if source is None or computed is None:
            differences.append(_difference("V011", "date", day if source else None, day if computed else None))
        else:
            differences = _compare_day(source, computed, tolerance_seconds)
        record["verification"] = {
            "status": "review" if differences else "match",
            "discrepancies": differences,
            "reviewed_by": None,
            "tolerance_seconds": tolerance_seconds,
        }
        output.append(record)
    return output


def _compare_day(source, computed, tolerance):
    from datetime import datetime

    expected = source["calculation_profile"]
    actual = computed["calculation_profile"]
    differences = []
    for field, code in PROFILE_FIELDS.items():
        left, right = expected.get(field), actual.get(field)
        if left is None or right is None or left != right:
            differences.append(_difference("V010" if left is None or right is None else code,
                                           f"calculation_profile.{field}", left, right))
    if differences:
        return differences

    observed = {key: value for key, value in (source.get("published") or {}).items()
                if key != "display"}
    values = computed["calculated"]
    if not observed:
        return [_difference("V010", "published", None, None)]

    def walk(field, left, right):
        if left is None or right is None:
            differences.append(_difference("V010", field, left, right))
        elif isinstance(left, dict) and isinstance(right, dict) and left:
            for key, value in left.items():
                walk(f"{field}.{key}", value, right.get(key))
        elif isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
            for index, (observed_item, calculated_item) in enumerate(zip(left, right)):
                walk(f"{field}[{index}]", observed_item, calculated_item)
        elif field.rsplit(".", 1)[-1] in ("at", "sunrise", "sunset", "next_sunrise"):
            try:
                a, b = datetime.fromisoformat(left), datetime.fromisoformat(right)
                if a.utcoffset() is None or b.utcoffset() is None:
                    raise ValueError("Missing time zone")
                if abs((a - b).total_seconds()) > tolerance:
                    differences.append(_difference("V012", field, left, right))
            except (TypeError, ValueError):
                differences.append(_difference("V004", field, left, right))
        elif left != right:
            differences.append(_difference("V012", field, left, right))

    for field, value in observed.items():
        walk(field, value, values.get(field))
    return differences
