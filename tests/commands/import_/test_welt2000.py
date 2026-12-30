# -*- coding: utf-8 -*-
"""Tests for ``import welt2000`` storing and updating airports."""

from __future__ import absolute_import

import pytest
from immobilus import immobilus

from skylines.model import Airport
from skylines.commands.import_.welt2000 import Welt2000
from tests.commands.import_.welt2000_lines import airport_with_extras, plain_airport


def _write(path, content):
    with open(path, "wb") as handle:
        handle.write(content)


def test_welt2000_imports_fields_updates_and_invalidates(db_session, app, tmpdir):
    path1 = str(tmpdir.join("welt1.txt"))
    path2 = str(tmpdir.join("welt2.txt"))

    # UTF-8 in the fixed-width name field (DB is UTF8; latin1 bytes are rejected).
    utf8_name = u"M\xfcllerberg"
    lines1 = (
        airport_with_extras(
            "MEIER",
            "MEIERSBERG GLD ",
            "EDKA",
            "A",
            "052",
            "08",
            "12287",
            "0189",
            "N505022",
            "E0061111",
            "DE",
        )
        + plain_airport("MULLR", utf8_name, "0500", "N483000", "E0090000", "DE")
        + plain_airport("OLDAP", "Old Airport", "0100", "N500000", "E0080000", "DE")
        # outlanding type digit 2 is ignored by the importer
        + plain_airport(
            "OUTLN",
            "Outlanding Spot",
            "0100",
            "N501000",
            "E0081000",
            "DE",
            type_digit="2",
        )
    )
    _write(path1, lines1)

    with app.app_context():
        with immobilus("2020-06-15 12:00:00"):
            Welt2000().run(commit=True, welt2000_path=path1)

    airports = {a.short_name: a for a in Airport.query().order_by(Airport.short_name)}
    assert set(airports) == {"MEIER", "MULLR", "OLDAP"}

    meier = airports["MEIER"]
    assert meier.name == "Meiersberg"
    assert meier.type == "glider_site"
    assert meier.icao == "EDKA"
    assert meier.altitude == 189.0
    assert meier.surface == "asphalt"
    assert meier.runway_len == 520
    assert meier.runway_dir == 80
    assert meier.frequency == 122.875
    assert meier.country_code == "DE"
    assert meier.valid_until is None
    assert meier.location.latitude == pytest.approx(50.839444, abs=1e-5)
    assert meier.location.longitude == pytest.approx(6.186389, abs=1e-5)

    mueller = airports["MULLR"]
    # https://github.com/skylines-project/skylines/issues/2789
    assert mueller.name == u"M\xfcllerberg"
    assert mueller.type == "airport"
    assert mueller.altitude == 500.0
    assert mueller.valid_until is None

    lines2 = airport_with_extras(
        "MEIER",
        "MEIERSBERG GLD ",
        "EDKA",
        "A",
        "060",
        "09",
        "12345",
        "0200",
        "N505022",
        "E0061111",
        "DE",
    )
    _write(path2, lines2)

    with app.app_context():
        with immobilus("2020-06-16 12:00:00"):
            Welt2000().run(commit=True, welt2000_path=path2)

    rows = Airport.query().order_by(Airport.short_name).all()
    assert [a.short_name for a in rows] == ["MEIER", "MULLR", "OLDAP"]

    meier = rows[0]
    assert meier.altitude == 200.0
    assert meier.runway_len == 600
    assert meier.runway_dir == 90
    assert meier.frequency == 123.45
    assert meier.valid_until is None

    mueller = rows[1]
    assert mueller.name == u"M\xfcllerberg"
    assert mueller.valid_until.year == 2020
    assert mueller.valid_until.month == 6
    assert mueller.valid_until.day == 16

    old = rows[2]
    assert old.name == "Old Airport"
    assert old.valid_until.year == 2020
    assert old.valid_until.month == 6
    assert old.valid_until.day == 16


def test_welt2000_updates_unicode_airport(db_session, app, tmpdir):
    path1 = str(tmpdir.join("welt_update1.txt"))
    path2 = str(tmpdir.join("welt_update2.txt"))
    _write(
        path1,
        plain_airport("MULLR", u"M\xfcllerberg", "0500", "N483000", "E0090000", "DE"),
    )
    _write(
        path2,
        plain_airport(
            "MULLR", u"M\xfcllerberg Nord", "0600", "N483000", "E0090000", "DE"
        ),
    )

    with app.app_context():
        with immobilus("2020-06-15 12:00:00"):
            Welt2000().run(commit=True, welt2000_path=path1)
        with immobilus("2020-06-16 12:00:00"):
            Welt2000().run(commit=True, welt2000_path=path2)

    airport = Airport.query().filter_by(short_name="MULLR").one()
    assert airport.name == u"M\xfcllerberg Nord"
    assert airport.altitude == 600.0
    assert airport.valid_until is None


def test_welt2000_without_commit_changes_nothing(db_session, app, tmpdir):
    path_seed = str(tmpdir.join("welt_seed.txt"))
    path_dry = str(tmpdir.join("welt_dry.txt"))

    _write(
        path_seed,
        airport_with_extras(
            "MEIER",
            "MEIERSBERG GLD ",
            "EDKA",
            "A",
            "052",
            "08",
            "12287",
            "0189",
            "N505022",
            "E0061111",
            "DE",
        )
        + plain_airport("OLDAP", "Old Airport", "0100", "N500000", "E0080000", "DE"),
    )

    with app.app_context():
        with immobilus("2020-06-15 12:00:00"):
            Welt2000().run(commit=True, welt2000_path=path_seed)

    before = {
        a.short_name: (a.altitude, a.valid_until, a.frequency)
        for a in Airport.query().all()
    }
    assert set(before) == {"MEIER", "OLDAP"}

    # Would update MEIER, add NEWAP, and invalidate OLDAP — if committed.
    _write(
        path_dry,
        airport_with_extras(
            "MEIER",
            "MEIERSBERG GLD ",
            "EDKA",
            "A",
            "060",
            "09",
            "12345",
            "0200",
            "N505022",
            "E0061111",
            "DE",
        )
        + plain_airport("NEWAP", "New Airport", "0150", "N510000", "E0085000", "DE"),
    )

    with app.app_context():
        with immobilus("2020-06-16 12:00:00"):
            Welt2000().run(commit=False, welt2000_path=path_dry)

    # Discard the uncommitted flush so we see the real database state.
    db_session.rollback()

    after = {
        a.short_name: (a.altitude, a.valid_until, a.frequency)
        for a in Airport.query().all()
    }
    assert after == before
