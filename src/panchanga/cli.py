"""Generate dated JSON records for offline consumers."""

import argparse
import json
from datetime import date, timedelta
from importlib.resources import files
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from .bundle import bundle
from .daily import Place, calculate_day
from .drik import AYANAMSHAS, SwissDrik
from .publication import PUBLICATIONS, records as publication_records
from .verify import compare


def main():
    parser = argparse.ArgumentParser(prog="panchanga")
    commands = parser.add_subparsers(dest="command", required=True)
    calculate = commands.add_parser("calculate")
    calculate.add_argument("--start", type=date.fromisoformat, required=True)
    calculate.add_argument("--end", type=date.fromisoformat)
    calculate.add_argument("--latitude", type=float, required=True)
    calculate.add_argument("--longitude", type=float, required=True)
    calculate.add_argument("--timezone", required=True)
    calculate.add_argument("--ayanamsha", choices=AYANAMSHAS, required=True)
    calculate.add_argument("--solar-horizon", choices=("apparent_upper_limb", "geometric_center"),
                           default="apparent_upper_limb")
    verify = commands.add_parser("compare")
    verify.add_argument("published", type=Path)
    verify.add_argument("calculated", type=Path)
    verify.add_argument("--tolerance-seconds", type=int, default=60)
    package = commands.add_parser("bundle")
    package.add_argument("reviewed", type=Path)
    package.add_argument("--output", type=Path, required=True)
    imported = commands.add_parser("publication")
    imported.add_argument("id", choices=tuple(PUBLICATIONS))
    for command in (calculate, verify, imported, commands.add_parser("schema")):
        command.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "bundle":
            bundle(json.loads(args.reviewed.read_text(encoding="utf-8-sig")), args.output)
            return
        if args.command == "schema":
            result = files("panchanga").joinpath("daily.schema.json").read_text(encoding="utf-8")
        elif args.command == "publication":
            records = list(publication_records(args.id))
            result = json.dumps(records, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        elif args.command == "compare":
            published = json.loads(args.published.read_text(encoding="utf-8-sig"))
            calculated = json.loads(args.calculated.read_text(encoding="utf-8-sig"))
            records = compare(published, calculated, args.tolerance_seconds)
            result = json.dumps(records, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        else:
            end = args.end or args.start
            if end < args.start:
                raise ValueError("End date must be on or after the start date")
            place = Place(args.latitude, args.longitude, args.timezone)
            backend = SwissDrik(args.ayanamsha, solar_horizon=args.solar_horizon)
            records = [
                calculate_day(args.start + timedelta(days=offset), place, backend)
                for offset in range((end - args.start).days + 1)
            ]
            result = json.dumps(records, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output:
            args.output.write_text(result, encoding="utf-8")
        else:
            print(result, end="")
    except (ImportError, OSError, ValueError, RuntimeError, ZoneInfoNotFoundError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
