"""Package reviewed publication records for Android assets."""

import json
from datetime import date
from importlib.resources import files
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

DISPLAY_FIELDS = (
    "samvatsara", "ayana", "ritu", "masa", "paksha", "tithi",
    "vara", "nakshatra", "yoga", "karana",
)


def bundle(records: list, output: Path) -> None:
    from jsonschema import Draft202012Validator, FormatChecker

    schema = json.loads(files("panchanga").joinpath("daily.schema.json").read_text(encoding="utf-8"))
    validate = Draft202012Validator(schema, format_checker=FormatChecker())
    assets = {}
    for record in records:
        error = next(validate.iter_errors(record), None)
        if error:
            raise ValueError(f"Invalid daily record at {error.json_path}: {error.message}")
        day = record["date"]
        institution = record["institution_id"]
        review = record["verification"]
        source = record["source"] or {}
        display = (record["published"] or {}).get("display")
        if not isinstance(institution, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", institution):
            raise ValueError(f"Invalid institution ID on {day}")
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError(f"Invalid date: {day}")
        if review["status"] != "verified" or not (review["reviewed_by"] or "").strip():
            raise ValueError(f"Verified record with named reviewer required on {day}")
        checksum = source.get("document_sha256")
        if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", checksum):
            raise ValueError(f"Source document SHA-256 required on {day}")
        if not isinstance(display, dict) or any(
            not isinstance(display.get(field), str) or not display[field].strip()
            for field in DISPLAY_FIELDS
        ):
            raise ValueError(f"Published display values required on {day}")
        asset = f"panchanga/{institution}/{day}.json"
        if asset in assets:
            raise ValueError(f"Duplicate institution and date: {institution} {day}")
        assets[asset] = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if not assets:
        raise ValueError("At least one verified record is required")
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path, content in sorted(assets.items()):
            archive.writestr(path, content)
