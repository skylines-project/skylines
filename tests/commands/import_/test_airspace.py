# -*- coding: utf-8 -*-
"""Tests for ``import airspace`` class mapping, limits, blacklist and re-import."""

from __future__ import absolute_import

import pytest
from geoalchemy2.shape import to_shape

from skylines.model import Airspace
from skylines.commands.import_.airspace import AirspaceCommand
from tests.data import add_fixtures
from tests.data import airspace as airspace_fixtures


OPENAIR_POLYGON = (
    u"DP 47:45:00 N 009:05:00 E\n"
    u"DP 47:45:00 N 009:15:00 E\n"
    u"DP 47:35:00 N 009:15:00 E\n"
    u"DP 47:35:00 N 009:05:00 E\n"
)


def _write(path, content):
    with open(path, "wb") as handle:
        handle.write(content.encode("latin1"))


@pytest.fixture
def airspace_workdir(app, tmpdir, monkeypatch):
    # https://github.com/skylines-project/skylines/issues/2787 — file:// paths
    # under SKYLINES_TEMPORARY_DIR have their parent folder deleted after import.
    work = tmpdir.mkdir("as_work")
    fixtures = tmpdir.mkdir("as_fixtures")
    monkeypatch.setitem(app.config, "SKYLINES_TEMPORARY_DIR", str(work))
    return fixtures


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("GND", "GND"),
        ("gnd", "GND"),
        ("SFC", "GND"),
        ("FL65", "FL 65"),
        ("fl 100", "FL 100"),
        ("1000 ft AGL", "1000 AGL"),
        ("1000 m AGL", "3280.8399 AGL"),
        ("500ft MSL", "500 MSL"),
        ("3000 m MSL", "9842.5197 MSL"),
        ("2500 m MSL", "8202.09975 MSL"),
        ("4500", "4500 MSL"),
        ("UNL", "FL 999"),
        ("NOTAM", "NOTAM"),
    ],
)
def test_normalise_height(raw, expected):
    assert AirspaceCommand().normalise_height(raw, "Test") == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("R", "RESTRICT"),
        ("Q", "DANGER"),
        ("P", "PROHIBITED"),
        ("CTR", "CTR"),
        ("A", "CLASSA"),
        ("C", "CLASSC"),
        ("D", "CLASSD"),
        ("W", "WAVE"),
        ("TMZ", "TMZ"),
        ("RMZ", "RMZ"),
        ("GP", "NOGLIDER"),
        ("ZZZ", "OTHER"),
    ],
)
def test_parse_airspace_class_openair(raw, expected):
    assert AirspaceCommand().parse_airspace_class_openair(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("A", "CLASSA"),
        ("C", "CLASSC"),
        ("G", "CLASSG"),
        ("Z", "OTHER"),
    ],
)
def test_parse_airspace_class_tnp(raw, expected):
    assert AirspaceCommand().parse_airspace_class_tnp(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("GSEC", "WAVE"),
        ("G", "WAVE"),
        ("CTR", "CTR"),
        ("RESTRICTED", "RESTRICT"),
        ("DANGER", "DANGER"),
        ("TMZ", "TMZ"),
        ("CLASS C", "CLASSC"),
        ("UNKNOWN", "OTHER"),
    ],
)
def test_parse_airspace_type_tnp(raw, expected):
    assert AirspaceCommand().parse_airspace_type_tnp(raw) == expected


def test_openair_import_blacklist_filter_and_limits(db_session, app, airspace_workdir):
    path = str(airspace_workdir.join("de.txt"))
    blacklist = str(airspace_workdir.join("blacklist.txt"))
    # Leading ``*`` comment is required for GDAL's OpenAir driver.
    content = (
        u"* test openair\n"
        u"AC R\n"
        u"AN Sperrgebiet \xdcberlingen\n"
        u"AL GND\n"
        u"AH FL65\n" + OPENAIR_POLYGON + u"\n"
        u"AC C\n"
        u"AN Blacklisted Zone\n"
        u"AL 1000 ft AGL\n"
        u"AH FL100\n"
        u"DP 50:30:00 N 006:00:00 E\n"
        u"DP 50:30:00 N 006:10:00 E\n"
        u"DP 50:20:00 N 006:10:00 E\n"
        u"DP 50:20:00 N 006:00:00 E\n"
        u"\n"
        u"AC W\n"
        u"AN Wave FL high\n"
        u"AL FL200\n"
        u"AH FL300\n"
        u"DP 48:00:00 N 008:00:00 E\n"
        u"DP 48:00:00 N 008:10:00 E\n"
        u"DP 47:50:00 N 008:10:00 E\n"
        u"DP 47:50:00 N 008:00:00 E\n"
    )
    _write(path, content)
    _write(blacklist, u"de Blacklisted Zone\n")

    with app.app_context():
        AirspaceCommand().run(
            airspace_list=None,
            airspace_blacklist=blacklist,
            country=["de"],
            url="file://" + path,
            filetype="openair",
            debug=False,
        )

    rows = Airspace.query().order_by(Airspace.name).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.name == u"Sperrgebiet \xdcberlingen"
    assert row.airspace_class == "RESTRICT"
    assert row.base == "GND"
    assert row.top == "FL 65"
    assert row.country_code == "de"
    geom = to_shape(row.the_geom)
    assert geom.geom_type == "Polygon"
    assert geom.bounds == pytest.approx(
        (9.08333333333333, 47.5833333333333, 9.25, 47.75), abs=1e-6
    )


def test_openair_reimport_replaces_country(db_session, app, airspace_workdir):
    add_fixtures(
        db_session, airspace_fixtures.test_airspace(country_code="de", name="Old DE")
    )
    add_fixtures(
        db_session, airspace_fixtures.test_airspace(country_code="at", name="Keep AT")
    )

    path = str(airspace_workdir.join("de_new.txt"))
    _write(
        path,
        u"* c\n"
        u"AC D\n"
        u"AN New Only\n"
        u"AL 500ft MSL\n"
        u"AH 3000 m MSL\n"
        u"DP 51:00:00 N 007:00:00 E\n"
        u"DP 51:00:00 N 007:10:00 E\n"
        u"DP 50:50:00 N 007:10:00 E\n"
        u"DP 50:50:00 N 007:00:00 E\n",
    )

    with app.app_context():
        AirspaceCommand().run(None, None, ["de"], "file://" + path, "openair", False)

    de_rows = Airspace.query().filter_by(country_code="de").all()
    assert len(de_rows) == 1
    assert de_rows[0].name == "New Only"
    assert de_rows[0].airspace_class == "CLASSD"
    assert de_rows[0].base == "500 MSL"
    assert de_rows[0].top == "9842.5197 MSL"
    assert Airspace.query().filter_by(country_code="at", name="Keep AT").count() == 1


def test_sua_import_type_mapping_and_nonascii(db_session, app, airspace_workdir):
    path = str(airspace_workdir.join("at.sua"))
    _write(
        path,
        u"INCLUDE=YES\n"
        u"TITLE=Wellengebiet \xdcberlingen\n"
        u"CLASS=R\n"
        u"TYPE=GSEC\n"
        u"BASE=GND\n"
        u"TOPS=FL100\n"
        u"POINT=N474500 E0090500\n"
        u"POINT=N474500 E0091500\n"
        u"POINT=N473500 E0091500\n"
        u"POINT=N473500 E0090500\n",
    )

    with app.app_context():
        AirspaceCommand().run(None, None, ["at"], "file://" + path, "sua", False)

    row = Airspace.query().filter_by(country_code="at").one()
    assert row.name == u"Wellengebiet \xdcberlingen"
    assert row.airspace_class == "WAVE"
    assert row.base == "GND"
    assert row.top == "FL 100"
    assert to_shape(row.the_geom).geom_type == "Polygon"
