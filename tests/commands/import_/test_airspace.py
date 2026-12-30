# -*- coding: utf-8 -*-
"""Tests for ``import airspace`` class mapping, limits, blacklist and re-import."""

from __future__ import absolute_import

import os
import sys

import click
import pytest
import requests
from click.testing import CliRunner
from geoalchemy2.shape import to_shape
from mock import patch

from skylines.commands import manager
from skylines.commands.import_.airspace import AirspaceCommand
from skylines.database import db
from skylines.model import Airspace
from tests.data import add_fixtures
from tests.data import airspace as airspace_fixtures


OPENAIR_POLYGON = (
    u"DP 47:45:00 N 009:05:00 E\n"
    u"DP 47:45:00 N 009:15:00 E\n"
    u"DP 47:35:00 N 009:15:00 E\n"
    u"DP 47:35:00 N 009:05:00 E\n"
)

VALID_OPENAIR = (
    u"* c\n"
    u"AC D\n"
    u"AN New Only\n"
    u"AL 500ft MSL\n"
    u"AH 3000 m MSL\n"
    u"DP 51:00:00 N 007:00:00 E\n"
    u"DP 51:00:00 N 007:10:00 E\n"
    u"DP 50:50:00 N 007:10:00 E\n"
    u"DP 50:50:00 N 007:00:00 E\n"
)


def _write(path, content):
    with open(path, "wb") as handle:
        handle.write(content.encode("latin1"))


@pytest.fixture
def airspace_workdir(app, tmpdir, monkeypatch):
    work = tmpdir.mkdir("as_work")
    fixtures = tmpdir.mkdir("as_fixtures")
    monkeypatch.setitem(app.config, "SKYLINES_TEMPORARY_DIR", str(work))
    return fixtures


def _seed_country(db_session, country_code, name):
    add_fixtures(
        db_session,
        airspace_fixtures.test_airspace(country_code=country_code, name=name),
    )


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
    _write(path, VALID_OPENAIR)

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


def test_missing_gdal_keeps_old_airspaces(
    db_session, app, airspace_workdir, monkeypatch
):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de.txt"))
    _write(path, VALID_OPENAIR)

    monkeypatch.setitem(sys.modules, "osgeo", None)

    with app.app_context():
        with pytest.raises(ImportError):
            AirspaceCommand().run(
                None, None, ["de"], "file://" + path, "openair", False
            )

    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1


def test_invalid_openair_keeps_old_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_bad.txt"))
    _write(path, u"this is not openair at all\njust random text\n")

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(
                None, None, ["de"], "file://" + path, "openair", False
            )

    assert "country de" in excinfo.value.format_message()
    assert path in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1


def test_invalid_sua_keeps_old_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "at", "Old AT")
    path = str(airspace_workdir.join("at_bad.sua"))
    _write(path, u"NOT A SUA FILE\n")

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(None, None, ["at"], "file://" + path, "sua", False)

    assert "country at" in excinfo.value.format_message()
    assert path in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="at", name="Old AT").count() == 1


def test_blacklisted_only_keeps_old_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_blacklisted.txt"))
    blacklist = str(airspace_workdir.join("blacklist.txt"))
    _write(
        path,
        u"* c\n"
        u"AC C\n"
        u"AN Blacklisted Zone\n"
        u"AL GND\n"
        u"AH FL65\n" + OPENAIR_POLYGON,
    )
    _write(blacklist, u"de Blacklisted Zone\n")

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(
                None, blacklist, ["de"], "file://" + path, "openair", False
            )

    assert "country de" in excinfo.value.format_message()
    assert path in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1


def test_save_failure_after_delete_rolls_back(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_new.txt"))
    _write(path, VALID_OPENAIR)

    original_commit = db.session.commit

    def commit_failing_when_inserting():
        # Allow the old delete-only commit path to succeed so a later
        # insert/commit failure is what we exercise.
        if db.session.new:
            raise RuntimeError("save failed")
        original_commit()

    with app.app_context():
        with patch.object(db.session, "commit", commit_failing_when_inserting):
            with pytest.raises(RuntimeError, match="save failed"):
                AirspaceCommand().run(
                    None, None, ["de"], "file://" + path, "openair", False
                )

    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1
    assert Airspace.query().filter_by(country_code="de", name="New Only").count() == 0


def test_list_continues_after_invalid_country(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    _seed_country(db_session, "at", "Old AT")

    bad = str(airspace_workdir.join("de_bad.txt"))
    good = str(airspace_workdir.join("at_good.txt"))
    listing = str(airspace_workdir.join("list.txt"))
    _write(bad, u"this is not openair at all\n")
    _write(good, VALID_OPENAIR)
    _write(
        listing,
        u"de openair file://{0}\n" u"at openair file://{1}\n".format(bad, good),
    )

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(listing, None, [], None, None, False)

    message = excinfo.value.format_message()
    failed = message.split("failed for:")[-1]
    assert "de" in failed
    assert "at" not in failed
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1
    at_rows = Airspace.query().filter_by(country_code="at").all()
    assert len(at_rows) == 1
    assert at_rows[0].name == "New Only"


def test_local_temp_file_kept_downloaded_folder_removed(
    db_session, app, airspace_workdir
):
    temp_dir = app.config["SKYLINES_TEMPORARY_DIR"]
    local_dir = os.path.join(temp_dir, "local_de")
    os.makedirs(local_dir)
    local_path = os.path.join(local_dir, "de.openair")
    _write(local_path, VALID_OPENAIR)

    with app.app_context():
        AirspaceCommand().run(
            None, None, ["de"], "file://" + local_path, "openair", False
        )

    assert os.path.isfile(local_path)
    assert os.path.isdir(local_dir)
    assert Airspace.query().filter_by(country_code="de", name="New Only").count() == 1

    source = str(airspace_workdir.join("at_src.txt"))
    _write(source, VALID_OPENAIR)
    download_dir = os.path.join(temp_dir, "at")
    download_path = os.path.join(download_dir, "at.openair")

    def fake_download(path, url):
        parent = os.path.dirname(path)
        if not os.path.exists(parent):
            os.makedirs(parent)
        with open(source, "rb") as src, open(path, "wb") as dst:
            dst.write(src.read())
        return path

    with app.app_context():
        with patch.object(AirspaceCommand, "download_file", side_effect=fake_download):
            AirspaceCommand().run(
                None,
                None,
                ["at"],
                "https://example.test/at.openair",
                "openair",
                False,
            )

    assert not os.path.exists(download_path)
    assert not os.path.exists(download_dir)
    assert Airspace.query().filter_by(country_code="at", name="New Only").count() == 1


def test_cli_invalid_file_exits_nonzero(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_bad.txt"))
    _write(path, u"this is not openair at all\n")

    with patch("skylines.commands._create_app", return_value=app):
        result = CliRunner().invoke(
            manager,
            [
                "import",
                "airspace",
                "--country",
                "de",
                "--url",
                "file://" + path,
                "--filetype",
                "openair",
            ],
        )

    assert result.exit_code != 0
    assert "Could not read airspace file" in result.output
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1


class _FakeResponse(object):
    def __init__(self, content):
        self._content = content

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size=8192):
        yield self._content

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_list_continues_after_failed_download(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    _seed_country(db_session, "at", "Old AT")

    listing = str(airspace_workdir.join("list.txt"))
    _write(
        listing,
        u"de openair https://example.test/de.txt\n"
        u"at openair https://example.test/at.txt\n",
    )

    def fake_get(url, stream=True, timeout=30):
        if url.endswith("/de.txt"):
            raise requests.exceptions.ConnectionError("download failed")
        return _FakeResponse(VALID_OPENAIR.encode("latin1"))

    with app.app_context():
        with patch("requests.get", side_effect=fake_get):
            with pytest.raises(click.ClickException) as excinfo:
                AirspaceCommand().run(listing, None, [], None, None, False)

    message = excinfo.value.format_message()
    failed = message.split("failed for:")[-1]
    assert "de" in failed
    assert "at" not in failed
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1
    at_rows = Airspace.query().filter_by(country_code="at").all()
    assert len(at_rows) == 1
    assert at_rows[0].name == "New Only"
    temp_dir = app.config["SKYLINES_TEMPORARY_DIR"]
    assert not os.path.exists(os.path.join(temp_dir, "de"))
    assert not os.path.exists(os.path.join(temp_dir, "at"))


def test_cli_failed_download_keeps_rows_and_exits_nonzero(
    db_session, app, airspace_workdir
):
    _seed_country(db_session, "de", "Old DE")
    url = "https://example.test/de.txt"

    def fake_get(request_url, stream=True, timeout=30):
        raise requests.exceptions.ConnectionError("download failed")

    with patch("skylines.commands._create_app", return_value=app):
        with patch("requests.get", side_effect=fake_get):
            result = CliRunner().invoke(
                manager,
                [
                    "import",
                    "airspace",
                    "--country",
                    "de",
                    "--url",
                    url,
                    "--filetype",
                    "openair",
                ],
            )

    assert result.exit_code != 0
    assert url in result.output
    assert "de" in result.output
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1
    assert not os.path.exists(os.path.join(app.config["SKYLINES_TEMPORARY_DIR"], "de"))
