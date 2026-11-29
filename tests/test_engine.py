from datetime import UTC, date, datetime, timedelta
from importlib.resources import files
import json
from zoneinfo import ZoneInfo

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from panchanga.core import elements, ghati_end, karana_name
from panchanga.daily import Place, calculate_day
from panchanga.drik import SwissDrik
from panchanga.verify import compare


def test_anga_boundaries_and_karana_cycle():
    assert elements(350, 2)["tithi"] == {"index": 2, "paksha": "Shukla"}
    assert elements(0, 180)["tithi"] == {"index": 16, "paksha": "Krishna"}
    assert elements(350, 10)["yoga"]["index"] == 1
    assert elements(0, 40)["nakshatra_pada"] == {"index": 13, "nakshatra": 4, "pada": 1}
    assert [karana_name(i) for i in (0, 1, 7, 8, 56, 57, 58, 59)] == [
        "Kimstughna", "Bava", "Vishti", "Bava", "Vishti", "Shakuni", "Chatushpada", "Naga"
    ]
    with pytest.raises(ValueError):
        karana_name(-1)


def test_ghati_preserves_offset_and_crosses_midnight():
    sunrise = datetime(2026, 3, 21, 6, 20, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert ghati_end(sunrise, 21, 16).isoformat() == "2026-03-21T14:50:24+05:30"
    assert ghati_end(sunrise, 50, 0).isoformat() == "2026-03-22T02:20:00+05:30"
    with pytest.raises(ValueError):
        ghati_end(sunrise, 0, 60)


class LinearGanita:
    profile = {"method": "test", "ayanamsha": None}
    start = datetime(2026, 3, 21, 6, tzinfo=UTC)

    def solar_event(self, after, place, *, rising):
        return after + timedelta(hours=6 if rising else 18)

    def longitudes(self, moment):
        elapsed_hours = (moment - self.start).total_seconds() / 3600
        return 0, (354 + elapsed_hours) % 360


def test_transitions_wrap_and_exclude_following_sunrise():
    day = calculate_day(date(2026, 3, 21), Place(0, 0, "UTC"), LinearGanita())
    karanas = day["calculated"]["transitions"]["karana"]
    assert [item["enters"]["index"] for item in karanas] == [0, 1, 2]
    assert karanas[0]["at"] == "2026-03-21T12:00:00.000+00:00"


@pytest.fixture(scope="module")
def day_record():
    return calculate_day(date(2026, 3, 21), Place(12.9716, 77.5946, "Asia/Kolkata"), SwissDrik("lahiri"))


def test_swiss_export_schema_and_transition_accuracy(day_record):
    schema = json.loads(files("panchanga").joinpath("daily.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(day_record)
    data = day_record["calculated"]
    assert data["sunrise"].startswith("2026-03-21T06:")
    assert data["vara"] == "Saturday"
    assert data["sunrise"] < data["sunset"] < data["next_sunrise"]
    backend = SwissDrik("lahiri")
    for field, events in data["transitions"].items():
        assert events
        for event in events:
            instant = datetime.fromisoformat(event["at"])
            before = elements(*backend.longitudes(instant - timedelta(seconds=1)))
            after = elements(*backend.longitudes(instant + timedelta(seconds=1)))
            assert before[field] != event["enters"]
            assert after[field] == event["enters"]


def test_comparison_preserves_source_and_checks_profile_first(day_record):
    from copy import deepcopy

    source = deepcopy(day_record)
    source["institution_id"] = "example"
    source["source"] = {"page": 12}
    source["published"] = {"at_sunrise": {"tithi": {"index": 30}}}
    source["calculated"] = None
    result, = compare([source], [day_record])
    assert result["published"] == source["published"]
    assert result["source"] == {"page": 12}
    assert result["verification"]["discrepancies"][0]["code"] == "V012"
    source["calculation_profile"]["method"] = "surya_siddhanta"
    result, = compare([source], [day_record])
    assert [item["code"] for item in result["verification"]["discrepancies"]] == ["V007"]
    assert source["calculated"] is None


def test_missing_dates_and_time_tolerance(day_record):
    from copy import deepcopy

    source = deepcopy(day_record)
    sunrise = datetime.fromisoformat(day_record["calculated"]["sunrise"])
    source["published"] = {"sunrise": (sunrise + timedelta(seconds=45)).isoformat()}
    assert compare([source], [day_record])[0]["verification"]["status"] == "match"
    assert compare([source], [day_record], 30)[0]["verification"]["status"] == "review"
    assert compare([], [day_record])[0]["verification"]["discrepancies"][0]["code"] == "V011"


def test_android_bundle_only_accepts_reviewed_source_records(day_record, tmp_path):
    from copy import deepcopy
    from zipfile import ZipFile

    from panchanga.bundle import DISPLAY_FIELDS, bundle

    source = deepcopy(day_record)
    source["institution_id"] = "srs"
    source["source"] = {"document_sha256": "a" * 64}
    source["published"] = {"display": {field: f"Test {field}" for field in DISPLAY_FIELDS}}
    path = tmp_path / "panchanga-assets.zip"
    with pytest.raises(ValueError, match="named reviewer"):
        bundle([source], path)
    assert not path.exists()
    source["verification"].update(status="verified", reviewed_by="Test reviewer")
    bundle([source], path)
    with ZipFile(path) as archive:
        assert archive.namelist() == ["panchanga/srs/2026-03-21.json"]
        assert json.loads(archive.read(archive.namelist()[0])) == source
    with pytest.raises(ValueError, match="Duplicate institution and date"):
        bundle([source, source], path)


def test_http_api_daily_record_and_validation():
    from fastapi.testclient import TestClient

    from panchanga.api import app

    client = TestClient(app)
    params = {
        "day": "2026-03-21", "latitude": 12.9716, "longitude": 77.5946,
        "timezone": "Asia/Kolkata", "ayanamsha": "lahiri",
    }
    response = client.get("/v1/panchanga", params=params)
    assert response.status_code == 200
    assert response.json()["verification"]["status"] == "pending"
    assert response.json()["date"] == params["day"]
    assert client.get("/v1/schema").json()["title"] == "Panchanga daily record"
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/v1/panchanga", params={**params, "timezone": "Unknown/Place"}).status_code == 422


def test_imported_resources_endpoint():
    from fastapi.testclient import TestClient

    from panchanga.api import app

    client = TestClient(app)
    data = client.get("/v1/resources").json()
    assert len(data["institutions"]["items"]) == 10
    assert data["institutions"]["items"][0]["id"] == "srs_mantralaya"
    assert len(data["festivals"]["days"]) == 38
    assert len(data["lunar_markers"]["items"]) == 19
    assert len(data["terminology"]["labels"]["nakshatra"]) == 27
    assert len(data["terminology"]["labels"]["samvatsara"]) == 60
    assert client.get("/v1/resources/lunar-markers").json()["data"] == data["lunar_markers"]
    event = client.get("/v1/resources/festivals/2026-03-19")
    assert event.json()["labels"]["en"] == "Chandramana Yugadi"
    assert event.json()["verification_status"] == "imported_unreviewed"
    assert client.get("/v1/resources/festivals/2026-03-20").status_code == 404


def test_sringeri_publication_records_are_schema_valid():
    from panchanga.publication import record, records, summary

    schema = json.loads(files("panchanga").joinpath("daily.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    items = records("sringeri_2026_27")
    assert len(items) == 385
    assert all(not list(validator.iter_errors(item)) for item in items)
    first = record("sringeri_2026_27", date(2026, 3, 19))
    assert first["institution_id"] == "sringeri_sharada_peetham"
    assert first["calculation_profile"]["method"] == "surya_siddhanta"
    published = first["published"]
    assert published["at_sunrise"]["tithi"] == {"index": 30, "paksha": "Krishna"}
    assert published["at_sunrise"]["karana"] == {"name": "Naga"}
    # Amavasya ends 0 ghati 34 vighati after the printed 06:39 sunrise.
    assert published["transitions"]["tithi"][0] == {
        "at": "2026-03-19T06:52:36.000+05:30", "enters": {"index": 1, "paksha": "Shukla"},
    }
    assert published["display"]["tithi"] == "ಅಮಾವಾಸ್ಯಾ"
    # A 60-ghati tithi lasts the full day and produces no transition.
    assert record("sringeri_2026_27", date(2026, 4, 1))["published"]["transitions"]["tithi"] == []
    assert record("sringeri_2026_27", date(2027, 4, 7))["published"].get("transitions") is None
    # The ten names corrected upstream in Dvija leave no breaks in the anga order.
    assert summary("sringeri_2026_27")["sequence_anomalies"] == []
    corrected = record("sringeri_2026_27", date(2026, 3, 31))["source"]["original"]["tithi"][1]
    assert (corrected["name"], corrected["name_source"]) == ("chaturdashi", "sequence_check")


def test_sequence_anomalies_flag_out_of_order_names():
    from panchanga.publication import sequence_anomalies

    def row(day, tithi, ghati=30, yoga="vishkambha"):
        return {"date": day, "paksha": "shukla",
                "tithi": [{"name": tithi, "ghati": ghati, "vighati": 0}],
                "nakshatra": [], "yoga": {"name": yoga, "ghati": 30, "vighati": 0}}

    data = {"days": [
        row("2026-03-28", "dashami", yoga="vishkambha"),
        row("2026-03-29", "ekadashi", ghati=60, yoga="ayushman"),  # skipped yoga is allowed
        row("2026-03-30", "ekadashi", yoga="saubhagya"),  # repeat after 60 ghati is allowed
        row("2026-03-31", "chaturthi", yoga="shobhana"),
    ]}
    assert sequence_anomalies(data) == {"2026-03-31": [{
        "field": "tithi", "name": "chaturthi", "index": 4, "previous_index": 11, "step": 23,
    }]}


def test_publication_compare_reports_profile_mismatch(day_record):
    from panchanga.publication import record

    source = record("sringeri_2026_27", date(2026, 3, 21))
    reviewed = compare([source], [day_record])[0]
    assert reviewed["verification"]["status"] == "review"
    assert {item["field"] for item in reviewed["verification"]["discrepancies"]} >= {
        "calculation_profile.method", "calculation_profile.latitude",
    }
    assert reviewed["source"]["original"]["date"] == "2026-03-21"


def test_publication_endpoints():
    from fastapi.testclient import TestClient

    from panchanga.api import app

    client = TestClient(app)
    listing = client.get("/v1/publications").json()["publications"]
    assert [item["id"] for item in listing] == ["sringeri_2026_27"]
    assert listing[0]["days"] == 385
    assert listing[0]["dataset_status"] == "draft_extraction_cross_checked"
    day = client.get("/v1/publications/sringeri_2026_27/days/2026-03-19")
    assert day.status_code == 200
    assert day.json()["published"]["vara"] == "Thursday"
    assert client.get("/v1/publications/sringeri_2026_27/days/2025-01-01").status_code == 404
    assert client.get("/v1/publications/unknown").status_code == 422
    source = client.get("/v1/publications/sringeri_2026_27/source")
    assert source.status_code == 200
    assert source.content == files("panchanga").joinpath(
        "publications", "sringeri_panchanga_2026_27.json").read_bytes()
    assert source.headers["x-asset-sha256"] == listing[0]["asset_sha256"]
    assert source.json()["publisher"] == "Sringeri Sharada Peetham"


def test_institution_days_use_madhva_nidhi_tokens():
    from fastapi.testclient import TestClient

    from panchanga.api import app

    client = TestClient(app)
    listing = client.get("/v1/institutions").json()["institutions"]
    assert [item["id"] for item in listing] == ["sringeri_sharada_peetham"]
    day = client.get("/v1/institutions/sringeri_sharada_peetham/days/2026-03-19").json()
    assert {key: day[key] for key in (
        "samvatsara", "ayana", "ritu", "masa", "paksha", "tithi",
        "vara", "nakshatra", "yoga", "karana", "source",
    )} == {
        "samvatsara": "PARABHAVA", "ayana": "UTTARAYANA", "ritu": "VASANTA", "masa": "CHAITRA",
        "paksha": "KRISHNA", "tithi": "AMAVASYA", "vara": "THURSDAY",
        "nakshatra": "UTTARA BHADRAPADA", "yoga": "SHUKLA", "karana": "NAGA",
        "source": "SRINGERI SHARADA PEETHAM",
    }
    assert day["derived"] == ["ayana", "ritu"]
    assert day["verification_status"] == "pending"
    # The app's Pausha token is PUSHYA; adhika months keep their prefix.
    assert client.get("/v1/institutions/sringeri_sharada_peetham/days/2027-01-20").json()["masa"] == "PUSHYA"
    adhika = client.get("/v1/institutions/sringeri_sharada_peetham/days/2026-06-01").json()
    assert (adhika["masa"], adhika["ritu"]) == ("ADHIKA JYESHTHA", "GRISHMA")
    # 2027-04-07 has no published tithi, so the app falls back to its own calculation.
    assert client.get("/v1/institutions/sringeri_sharada_peetham/days/2027-04-07").status_code == 404
    week = client.get("/v1/institutions/sringeri_sharada_peetham/days",
                      params={"start": "2026-03-19", "end": "2026-03-25"}).json()["days"]
    assert [item["date"] for item in week][::6] == ["2026-03-19", "2026-03-25"]
    assert client.get("/v1/institutions/sringeri_sharada_peetham/days",
                      params={"start": "2026-03-19", "end": "2027-12-31"}).status_code == 422
    assert client.get("/v1/institutions/srs_mantralaya/days/2026-03-19").status_code == 422
