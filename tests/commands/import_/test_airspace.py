# -*- coding: utf-8 -*-
"""Tests for ``import airspace`` class mapping, limits, blacklist and re-import."""

import os
from unittest.mock import patch

import click
import pytest
import requests
from click.testing import CliRunner
from geoalchemy2.shape import to_shape
from shapely.geometry import Point

from skylines.commands import manager
from skylines.commands.import_.airspace import AirspaceCommand
from skylines.database import db
from skylines.model import Airspace
from tests.data import add_fixtures
from tests.data import airspace as airspace_fixtures

OPENAIR_POLYGON = (
    "DP 47:45:00 N 009:05:00 E\n"
    "DP 47:45:00 N 009:15:00 E\n"
    "DP 47:35:00 N 009:15:00 E\n"
    "DP 47:35:00 N 009:05:00 E\n"
)

INSIDE_POINT = Point(9.1666666667, 47.6666666667)

VALID_OPENAIR = (
    "* c\n"
    "AC D\n"
    "AN New Only\n"
    "AL 500ft MSL\n"
    "AH 3000 m MSL\n"
    "DP 51:00:00 N 007:00:00 E\n"
    "DP 51:00:00 N 007:10:00 E\n"
    "DP 50:50:00 N 007:10:00 E\n"
    "DP 50:50:00 N 007:00:00 E\n"
)


def _write(path, content):
    with open(path, "wb") as handle:
        handle.write(content.encode("utf-8"))


def _openair(
    name,
    airspace_class="D",
    ay=None,
    base="GND",
    top="FL65",
    polygon=OPENAIR_POLYGON,
    extra="",
):
    lines = ["AC {0}\n".format(airspace_class)]
    if ay is not None:
        lines.append("AY {0}\n".format(ay))
    lines.append("AN {0}\n".format(name))
    if extra:
        lines.append(extra)
        if not extra.endswith("\n"):
            lines.append("\n")
    lines.append("AL {0}\n".format(base))
    lines.append("AH {0}\n".format(top))
    lines.append(polygon)
    return "".join(lines)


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


def _import_file(app, path, country="de", blacklist=None, debug=False):
    with app.app_context():
        AirspaceCommand().run(
            None, blacklist, [country], "file://" + path, "openair", debug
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
        ("0 m AGL", "0.0 AGL"),
        ("1000 m AGL", "3280.8399 AGL"),
        ("500ft MSL", "500 MSL"),
        ("0 m MSL", "0.0 MSL"),
        ("3000 m MSL", "9842.5197 MSL"),
        ("2500 m MSL", "8202.09975 MSL"),
        ("10000000 m MSL", "32808399.0 MSL"),
        ("0 m", "0.0 MSL"),
        ("4500", "4500 MSL"),
        ("UNL", "FL 999"),
        ("NOTAM", "NOTAM"),
        ("10000ft STD", "FL 100"),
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
        ("UNC", "OTHER"),
        ("ZZZ", "OTHER"),
    ],
)
def test_parse_airspace_class_openair(raw, expected):
    assert AirspaceCommand().parse_airspace_class_openair(raw) == expected


@pytest.mark.parametrize(
    "ay,expected",
    [
        ("CTR", "CTR"),
        ("P", "PROHIBITED"),
        ("R", "RESTRICT"),
        ("TRA", "RESTRICT"),
        ("TSA", "RESTRICT"),
        ("Q", "DANGER"),
        ("WARNING", "DANGER"),
        ("ALERT", "DANGER"),
        ("MTA", "DANGER"),
        ("TMZ", "TMZ"),
        ("RMZ", "RMZ"),
        ("MATZ", "MATZ"),
        ("GSEC", "WAVE"),
    ],
)
def test_openair_ay_class_mapping(db_session, app, airspace_workdir, ay, expected):
    path = str(airspace_workdir.join("de.txt"))
    _write(path, _openair("Mapped " + ay, airspace_class="UNC", ay=ay))
    _import_file(app, path)

    row = Airspace.query().filter_by(country_code="de").one()
    assert row.name == "Mapped " + ay
    assert row.airspace_class == expected
    assert row.base == "GND"
    assert row.top == "FL 65"
    assert to_shape(row.the_geom).contains(INSIDE_POINT)


def test_openair_ac_fallback_and_unc_other(db_session, app, airspace_workdir):
    path = str(airspace_workdir.join("de.txt"))
    _write(
        path,
        _openair("Class D", airspace_class="D", ay="NONE")
        + "\n"
        + _openair("No AY", airspace_class="C")
        + "\n"
        + _openair("Unknown UNC", airspace_class="UNC", ay="ASRA"),
    )
    _import_file(app, path)

    rows = dict((row.name, row) for row in Airspace.query().all())
    assert rows["Class D"].airspace_class == "CLASSD"
    assert rows["No AY"].airspace_class == "CLASSC"
    assert rows["Unknown UNC"].airspace_class == "OTHER"
    for row in rows.values():
        assert to_shape(row.the_geom).contains(INSIDE_POINT)


def test_openair_import_blacklist_filter_and_limits(db_session, app, airspace_workdir):
    path = str(airspace_workdir.join("de.txt"))
    blacklist = str(airspace_workdir.join("blacklist.txt"))
    content = (
        "* test openair\n"
        "AC R\n"
        "AN Sperrgebiet Überlingen\n"
        "AL GND\n"
        "AH FL65\n" + OPENAIR_POLYGON + "\n"
        "AC C\n"
        "AN Blacklisted Zone\n"
        "AL 1000 ft AGL\n"
        "AH FL100\n"
        "DP 50:30:00 N 006:00:00 E\n"
        "DP 50:30:00 N 006:10:00 E\n"
        "DP 50:20:00 N 006:10:00 E\n"
        "DP 50:20:00 N 006:00:00 E\n"
        "\n"
        "AC W\n"
        "AN Wave FL high\n"
        "AL FL200\n"
        "AH FL300\n"
        "DP 48:00:00 N 008:00:00 E\n"
        "DP 48:00:00 N 008:10:00 E\n"
        "DP 47:50:00 N 008:10:00 E\n"
        "DP 47:50:00 N 008:00:00 E\n"
    )
    _write(path, content)
    _write(blacklist, "de Blacklisted Zone\n")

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
    assert row.name == "Sperrgebiet Überlingen"
    assert row.airspace_class == "RESTRICT"
    assert row.base == "GND"
    assert row.top == "FL 65"
    assert row.country_code == "de"
    geom = to_shape(row.the_geom)
    assert geom.geom_type == "Polygon"
    assert geom.contains(INSIDE_POINT)
    assert geom.bounds == pytest.approx(
        (9.08333333333333, 47.5833333333333, 9.25, 47.75), abs=1e-6
    )


def test_utf8_name_and_nonascii_blacklist(db_session, app, airspace_workdir, capsys):
    path = str(airspace_workdir.join("ro.txt"))
    blacklist = str(airspace_workdir.join("blacklist.txt"))
    _write(
        path,
        _openair("LRR174 BUZIAŞ", ay="R")
        + "\n"
        + _openair("LRTSA59 BUZĂU (LIMITS BY NOTAM)", ay="TSA"),
    )
    _write(blacklist, "ro LRR174 BUZIAŞ\n")

    with app.app_context():
        AirspaceCommand().run(
            None, blacklist, ["ro"], "file://" + path, "openair", False
        )

    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert "BUZIAŞ" in output

    row = Airspace.query().filter_by(country_code="ro").one()
    assert row.name == "LRTSA59 BUZĂU (LIMITS BY NOTAM)"
    assert row.airspace_class == "RESTRICT"
    assert to_shape(row.the_geom).contains(INSIDE_POINT)


def test_gb_import_removes_old_uk_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "uk", "Old UK")
    _seed_country(db_session, "gb", "Old GB")
    _seed_country(db_session, "de", "Keep DE")
    path = str(airspace_workdir.join("gb.txt"))
    _write(path, VALID_OPENAIR)
    _import_file(app, path, country="gb")

    assert Airspace.query().filter_by(country_code="uk").count() == 0
    gb_rows = Airspace.query().filter_by(country_code="gb").all()
    assert len(gb_rows) == 1
    assert gb_rows[0].name == "New Only"
    assert Airspace.query().filter_by(country_code="de", name="Keep DE").count() == 1


def test_openair_reimport_replaces_country(db_session, app, airspace_workdir):
    add_fixtures(
        db_session, airspace_fixtures.test_airspace(country_code="de", name="Old DE")
    )
    add_fixtures(
        db_session, airspace_fixtures.test_airspace(country_code="at", name="Keep AT")
    )

    path = str(airspace_workdir.join("de_new.txt"))
    _write(path, VALID_OPENAIR)
    _import_file(app, path)

    de_rows = Airspace.query().filter_by(country_code="de").all()
    assert len(de_rows) == 1
    assert de_rows[0].name == "New Only"
    assert de_rows[0].airspace_class == "CLASSD"
    assert de_rows[0].base == "500 MSL"
    assert de_rows[0].top == "9842.5197 MSL"
    assert Airspace.query().filter_by(country_code="at", name="Keep AT").count() == 1


def test_std_height_stored_as_flight_level(db_session, app, airspace_workdir):
    path = str(airspace_workdir.join("hr.txt"))
    _write(
        path,
        _openair("TMA SPLIT 3", airspace_class="C", ay="TMA", top="10000ft STD"),
    )
    _import_file(app, path, country="hr")

    row = Airspace.query().filter_by(country_code="hr").one()
    assert row.top == "FL 100"
    assert row.airspace_class == "CLASSC"


def test_arc_and_circle_skipped_others_imported(
    db_session, app, airspace_workdir, capsys
):
    path = str(airspace_workdir.join("de.txt"))
    arc = (
        "AC Q\n"
        "AN Arc Zone\n"
        "AL GND\n"
        "AH FL65\n"
        "V X=47:40:00 N 009:10:00 E\n"
        "V D=+\n"
        "DA 5,0,90\n"
    )
    circle = (
        "AC Q\n"
        "AN Circle Zone\n"
        "AL GND\n"
        "AH FL65\n"
        "V X=47:40:00 N 009:10:00 E\n"
        "DC 5\n"
    )
    _write(path, _openair("Keep Zone") + "\n" + arc + "\n" + circle)
    _import_file(app, path)

    captured = capsys.readouterr()
    err = captured.err
    assert "Arc Zone" in err
    assert "Circle Zone" in err
    rows = Airspace.query().filter_by(country_code="de").all()
    assert len(rows) == 1
    assert rows[0].name == "Keep Zone"


def test_bad_line_between_ac_and_an_reported_once(
    db_session, app, airspace_workdir, capsys
):
    path = str(airspace_workdir.join("de.txt"))
    _write(
        path,
        "AC D\n"
        "THIS IS NOT A VALID LINE\n"
        "AN Broken Zone\n"
        "AL GND\n"
        "AH FL65\n" + OPENAIR_POLYGON + "\n" + _openair("Good Zone"),
    )
    _import_file(app, path)

    captured = capsys.readouterr()
    err = captured.err
    assert err.count("Could not read airspace") == 1
    rows = Airspace.query().filter_by(country_code="de").all()
    assert len(rows) == 1
    assert rows[0].name == "Good Zone"
    assert Airspace.query().filter_by(name="Broken Zone").count() == 0


def test_non_utf8_file_keeps_old_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_latin1.txt"))
    with open(path, "wb") as handle:
        handle.write("AC D\nAN Überlingen\nAL GND\nAH FL65\n".encode("latin1"))
        handle.write(OPENAIR_POLYGON.encode("ascii"))

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(
                None, None, ["de"], "file://" + path, "openair", False
            )

    assert "country de" in excinfo.value.format_message()
    assert path in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1


def test_sua_filetype_rejected(db_session, app, airspace_workdir):
    _seed_country(db_session, "at", "Old AT")
    path = str(airspace_workdir.join("at.sua"))
    _write(path, VALID_OPENAIR)

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(None, None, ["at"], "file://" + path, "sua", False)

    assert "sua" in excinfo.value.format_message()
    assert "at" in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="at", name="Old AT").count() == 1


def test_sua_list_line_rejected(db_session, app, airspace_workdir):
    _seed_country(db_session, "at", "Old AT")
    path = str(airspace_workdir.join("at.sua"))
    listing = str(airspace_workdir.join("list.txt"))
    _write(path, VALID_OPENAIR)
    _write(listing, "at sua file://{0}\n".format(path))

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(listing, None, [], None, None, False)

    assert "at" in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="at", name="Old AT").count() == 1


def test_invalid_openair_keeps_old_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_bad.txt"))
    _write(path, "this is not openair at all\njust random text\n")

    with app.app_context():
        with pytest.raises(click.ClickException) as excinfo:
            AirspaceCommand().run(
                None, None, ["de"], "file://" + path, "openair", False
            )

    assert "country de" in excinfo.value.format_message()
    assert path in excinfo.value.format_message()
    assert Airspace.query().filter_by(country_code="de", name="Old DE").count() == 1


def test_blacklisted_only_keeps_old_airspaces(db_session, app, airspace_workdir):
    _seed_country(db_session, "de", "Old DE")
    path = str(airspace_workdir.join("de_blacklisted.txt"))
    blacklist = str(airspace_workdir.join("blacklist.txt"))
    _write(
        path,
        "* c\n"
        "AC C\n"
        "AN Blacklisted Zone\n"
        "AL GND\n"
        "AH FL65\n" + OPENAIR_POLYGON,
    )
    _write(blacklist, "de Blacklisted Zone\n")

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
    _write(bad, "this is not openair at all\n")
    _write(good, VALID_OPENAIR)
    _write(
        listing,
        "de openair file://{0}\n" "at openair file://{1}\n".format(bad, good),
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
    _write(path, "this is not openair at all\n")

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
        "de openair https://example.test/de.txt\n"
        "at openair https://example.test/at.txt\n",
    )

    def fake_get(url, stream=True, timeout=30):
        if url.endswith("/de.txt"):
            raise requests.exceptions.ConnectionError("download failed")
        return _FakeResponse(VALID_OPENAIR.encode("utf-8"))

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


def test_country_filter_is_case_insensitive(db_session, app, airspace_workdir):
    # The --country filter is applied to the country codes from the list
    # file, so this must go through the list file branch. The direct --url
    # branch lowercases the country code in import_airspace() already.
    path = str(airspace_workdir.join("zz.txt"))
    listing = str(airspace_workdir.join("list.txt"))
    _write(
        path,
        "* c\n"
        "AC D\n"
        "AN Case Filter Zone\n"
        "AL 500ft MSL\n"
        "AH 3000 m MSL\n" + OPENAIR_POLYGON,
    )
    _write(listing, "zz openair file://{0}\n".format(path))

    with app.app_context():
        AirspaceCommand().run(listing, None, ["ZZ"], None, None, False)

    count = (
        Airspace.query().filter_by(country_code="zz", name="Case Filter Zone").count()
    )
    assert count == 1
