# -*- coding: utf-8 -*-
from __future__ import absolute_import, unicode_literals

import os
from datetime import datetime

import pytest
from immobilus import immobilus

from skylines.commands.import_.cup import CupCommand, CupImportError
from skylines.lib.waypoints.cup import CupParseError
from skylines.model import Airport
from skylines.model.geo import Location
from tests.commands.import_.cup_lines import HEADER_2018, _row, _write


NOW = datetime(2020, 6, 15, 12, 0, 0)


def _airport(code, country, name, latitude, longitude, **kwargs):
    airport = Airport(
        name=name,
        short_name=code,
        icao=kwargs.pop("icao", code if code and len(code) == 4 else None),
        country_code=country,
        type=kwargs.pop("type", "airport"),
    )
    airport.location = Location(latitude=latitude, longitude=longitude)
    for key, value in kwargs.items():
        setattr(airport, key, value)
    return airport


def _seed(db_session, *airports):
    for airport in airports:
        db_session.add(airport)
    db_session.commit()


def test_import_fields_updates_and_invalidates_only_country(db_session, app, tmpdir):
    _seed(
        db_session,
        _airport(
            "EDKA",
            "DE",
            "Old name",
            50.5,
            7.5,
            type="glider_site",
            surface="asphalt",
            valid_until=datetime(2020, 6, 16),
        ),
        _airport("OLD", "DE", "Old field", 51.0, 8.0),
        _airport("HIST", "DE", "History", 52.0, 9.0, valid_until=datetime(2020, 6, 14)),
        _airport("FR1", "FR", "French field", 48.0, 2.0),
    )
    path = _write(
        tmpdir,
        _row(
            name="Müllerberg",
            code="EDKA",
            elev="500m",
            rwdir="080",
            rwlen="600m",
            freq="122.875",
        )
        + _row(
            name="New Field",
            code="",
            lat="5100.000N",
            lon="00800.000E",
            elev="15ft",
            style=4,
            rwdir="360",
            rwlen="1000ft",
        ),
    )

    with app.app_context(), immobilus("2020-06-15 12:00:00"):
        result = CupCommand().run(commit=True, country="DE", cup_path=path)

    assert result == {"added": 1, "updated": 1, "invalidated": 1}
    updated = Airport.query().filter_by(short_name="EDKA").one()
    assert updated.name == "Müllerberg"
    assert updated.type == "airport"
    assert updated.surface is None
    assert updated.altitude == 500.0
    assert updated.runway_dir == 80
    assert updated.runway_len == 600
    assert updated.frequency == 122.875
    assert updated.valid_until is None

    added = Airport.query().filter_by(short_name=None, country_code="DE").one()
    assert added.name == "New Field"
    assert added.icao is None
    assert added.altitude == pytest.approx(4.572)
    assert added.runway_dir == 0
    assert added.runway_len == 305
    assert added.valid_until is None

    assert Airport.query().filter_by(short_name="OLD").one().valid_until == NOW
    assert Airport.query().filter_by(short_name="HIST").one().valid_until == datetime(
        2020, 6, 14
    )
    french = Airport.query().filter_by(short_name="FR1").one()
    assert french.valid_until is None
    assert french.name == "French field"


def test_real_empty_master_clears_only_that_country(db_session, app):
    _seed(
        db_session,
        _airport("AD1", "AD", "Andorra old", 42.5, 1.5),
        _airport("DE1", "DE", "German field", 50.0, 8.0),
    )
    path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "data",
        "waypoints",
        "AD-WPT-National-OpenAIP.cup",
    )

    with app.app_context(), immobilus("2020-06-15 12:00:00"):
        result = CupCommand().run(commit=True, country="AD", cup_path=path)

    assert result == {"added": 0, "updated": 0, "invalidated": 1}
    assert Airport.query().filter_by(short_name="AD1").one().valid_until == NOW
    assert Airport.query().filter_by(short_name="DE1").one().valid_until is None


@pytest.mark.parametrize("header", [HEADER_2018, ""])
def test_empty_and_header_only_master_clear_country(db_session, app, tmpdir, header):
    _seed(db_session, _airport("DE1", "DE", "German field", 50.0, 8.0))
    path = _write(tmpdir, "", header=header)

    with app.app_context(), immobilus("2020-06-15 12:00:00"):
        result = CupCommand().run(commit=True, country="DE", cup_path=path)

    assert result["invalidated"] == 1
    assert Airport.query().filter_by(short_name="DE1").one().valid_until == NOW


def test_parse_failure_changes_nothing(db_session, app, tmpdir):
    _seed(db_session, _airport("DE1", "DE", "German field", 50.0, 8.0))
    path = _write(tmpdir, _row(code="NEW") + _row(code="BAD", lat="9100.000N"))

    with app.app_context(), pytest.raises(CupParseError):
        CupCommand().run(commit=True, country="DE", cup_path=path)

    assert Airport.query().count() == 1
    assert Airport.query().one().short_name == "DE1"
    assert Airport.query().one().valid_until is None


def test_ambiguous_match_rolls_back_whole_country(db_session, app, tmpdir):
    _seed(db_session, _airport("ONE", "DE", "Same", 50.5, 7.5, altitude=100.0))
    path = _write(
        tmpdir,
        _row(name="Same", code="ONE", elev="200m")
        + _row(name="Same", code="TWO", elev="300m"),
    )

    with app.app_context(), pytest.raises(CupImportError):
        CupCommand().run(commit=True, country="DE", cup_path=path)

    airport = Airport.query().one()
    assert airport.short_name == "ONE"
    assert airport.altitude == 100.0
    assert airport.valid_until is None


@pytest.mark.parametrize("code", ["DUP", None])
def test_ambiguous_existing_rows_roll_back_whole_country(db_session, app, tmpdir, code):
    _seed(
        db_session,
        _airport(code, "DE", "Same", 50.5, 7.5, altitude=100.0),
        _airport(code, "DE", "Same", 50.5, 7.5, altitude=200.0),
    )
    path = _write(tmpdir, _row(name="Same", code=code or "", elev="300m"))

    with app.app_context(), pytest.raises(CupImportError, match="ambiguous CUP match"):
        CupCommand().run(commit=True, country="DE", cup_path=path)

    airports = Airport.query().order_by(Airport.id).all()
    assert [airport.altitude for airport in airports] == [100.0, 200.0]
    assert all(airport.valid_until is None for airport in airports)


def test_existing_empty_code_and_changed_code_match_by_name_location(
    db_session, app, tmpdir
):
    _seed(
        db_session,
        _airport(None, "DE", "Empty Field", 50.5, 7.5, type="glider_site"),
        _airport("OLD", "DE", "Changed Code", 51.5, 8.5),
    )
    path = _write(
        tmpdir,
        _row(name="empty   field", code="")
        + _row(name="Changed Code", code="NEW", lat="5130.000N", lon="00830.000E"),
    )

    with app.app_context(), immobilus("2020-06-15 12:00:00"):
        result = CupCommand().run(commit=True, country="DE", cup_path=path)

    assert result == {"added": 0, "updated": 2, "invalidated": 0}
    assert Airport.query().count() == 2
    empty = Airport.query().filter_by(short_name=None).one()
    assert empty.name == "empty   field"
    assert empty.type == "airport"
    assert Airport.query().filter_by(short_name="NEW").one().name == "Changed Code"
    assert Airport.query().filter_by(short_name="OLD").count() == 0


def test_dry_run_rolls_back(db_session, app, tmpdir):
    _seed(db_session, _airport("DE1", "DE", "German field", 50.0, 8.0))
    path = _write(tmpdir, _row(code="NEW"))

    with app.app_context(), immobilus("2020-06-15 12:00:00"):
        result = CupCommand().run(commit=False, country="DE", cup_path=path)

    assert result == {"added": 1, "updated": 0, "invalidated": 1}
    assert Airport.query().count() == 1
    assert Airport.query().one().short_name == "DE1"
    assert Airport.query().one().valid_until is None
