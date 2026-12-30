# -*- coding: utf-8 -*-
from __future__ import absolute_import, unicode_literals

import os

import pytest

from skylines.lib.waypoints import cup as cup_module
from skylines.lib.waypoints.cup import CupParseError, identity_key, parse_cup
from tests.commands.import_.cup_lines import HEADER_2022, _parse, _row


def test_parse_2018_fields_utf8_and_quoted_csv(tmpdir):
    waypoints = _parse(
        tmpdir,
        _row(
            name='Müllerberg, "Nord"',
            elev="500.0m",
            rwdir="080",
            rwlen="600.0m",
            freq="122.875",
            desc="Grass, main",
        ),
    )

    assert len(waypoints) == 1
    waypoint = waypoints[0]
    assert waypoint.name == 'Müllerberg, "Nord"'
    assert waypoint.short_name == "EDKA"
    assert waypoint.icao == "EDKA"
    assert waypoint.country_code == "DE"
    assert waypoint.latitude == pytest.approx(50.5)
    assert waypoint.longitude == pytest.approx(7.5)
    assert waypoint.altitude == 500.0
    assert waypoint.type == "airport"
    assert waypoint.surface is None
    assert waypoint.runway_dir == 80
    assert waypoint.runway_len == 600
    assert waypoint.freq == 122.875


def test_parse_2022_layout_and_units(tmpdir):
    waypoints = _parse(
        tmpdir,
        _row(
            code="ABCD",
            lat="5100.000N",
            lon="00800.000E",
            elev="15ft",
            style=4,
            rwdir="360",
            rwlen="1000ft",
            rwwidth="20.0m",
            freq="123.450",
        ),
        header=HEADER_2022,
    )

    waypoint = waypoints[0]
    assert waypoint.altitude == pytest.approx(4.572)
    assert waypoint.runway_dir == 0
    assert waypoint.runway_len == 305
    assert waypoint.freq == 123.45


def test_2022_userdata_and_pics_are_tolerated(tmpdir):
    header = HEADER_2022.rstrip("\n") + ",userdata,pics\n"
    content = _row(rwwidth="", desc="description")[:-1] + ",details,a.jpg;b.jpg\n"
    waypoints = _parse(tmpdir, content, header=header)
    assert len(waypoints) == 1


def test_only_airfield_styles_are_returned(tmpdir):
    content = "".join(
        (
            _row(name="Unknown", code="STYLE0", style=0),
            _row(name="Normal", code="STYLE1", style=1),
            _row(name="Airfield", code="AIR2", style=2),
            _row(name="Outlanding", code="OUT3", style=3),
            _row(name="Home", code="HOME4", style=4),
            _row(name="Alias", code="ALIAS5", style=5),
            _row(name="Pass", code="PASS6", style=6),
            _row(name="Reporting", code="RPP19", style=19),
            _row(name="PG takeoff", code="PG20", style=20),
            _row(name="PG landing", code="PG21", style=21),
            _row(name="Thermal", code="HOT2", style=2, desc="Hotspot example"),
        )
    )
    waypoints = _parse(tmpdir, content)
    assert {waypoint.short_name for waypoint in waypoints} == {
        "AIR2",
        "HOME4",
        "ALIAS5",
    }
    assert all(waypoint.type == "airport" for waypoint in waypoints)


def test_empty_header_only_and_non_airfield_files_return_no_airfields(tmpdir):
    assert _parse(tmpdir, "", header="") == []
    assert _parse(tmpdir, "") == []
    content = _row(name="Hospital", code="LFTX", country="AD", style=0) + _row(
        name="Reporting", code="DCCAN", country="AD", style=19
    )
    assert _parse(tmpdir, content, country="AD") == []


def test_real_andorra_file_has_no_airfields():
    path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "data",
        "waypoints",
        "AD-WPT-National-OpenAIP.cup",
    )
    assert parse_cup(path, "AD") == []


def test_empty_code_uses_name_and_location_identity(tmpdir):
    content = _row(name="First", code="") + _row(
        name="Second", code="", lat="5031.000N"
    )
    waypoints = _parse(tmpdir, content)
    assert len(waypoints) == 2
    assert all(waypoint.short_name is None for waypoint in waypoints)
    assert all(waypoint.icao is None for waypoint in waypoints)
    keys = {
        identity_key(
            waypoint.country_code,
            waypoint.short_name,
            waypoint.name,
            waypoint.latitude,
            waypoint.longitude,
        )
        for waypoint in waypoints
    }
    assert len(keys) == 2


def test_duplicate_identities_are_rejected(tmpdir):
    with pytest.raises(CupParseError, match="duplicate airfield identity"):
        _parse(tmpdir, _row(name="Same", code="") + _row(name="Same", code=""))
    with pytest.raises(CupParseError, match="duplicate airfield identity"):
        _parse(
            tmpdir,
            _row(name="One", code="DUP")
            + _row(name="Two", code="DUP", lat="5031.000N"),
        )


def test_invalid_optional_values_become_null_with_warnings(tmpdir):
    content = _row(
        code="GOOD",
        elev="15ft",
        rwdir="360",
        rwlen="1000ft",
        freq="122.875",
    ) + _row(
        code="BAD",
        elev="invalid",
        rwdir="361",
        rwlen="40000m",
        freq="118.020",
    )
    with pytest.warns(UserWarning) as recorded:
        waypoints = _parse(tmpdir, content)

    assert waypoints[0].altitude == pytest.approx(4.572)
    assert waypoints[0].runway_dir == 0
    assert waypoints[0].runway_len == 305
    assert waypoints[0].freq == 122.875
    assert waypoints[1].altitude is None
    assert waypoints[1].runway_dir is None
    assert waypoints[1].runway_len is None
    assert waypoints[1].freq is None
    assert len(recorded) == 4


@pytest.mark.parametrize(
    "content",
    [
        _row(lat="9100.000N"),
        _row(lon="18100.000E"),
        _row(lat="5060.000N"),
        _row(name=""),
        _row(country="FR"),
        _row(style="invalid"),
        _row(style=22),
        "only,three,fields\n",
        '"Unterminated,EDKA,DE,5030.000N,00730.000E,100m,2\n',
    ],
)
def test_invalid_required_data_is_rejected(tmpdir, content):
    with pytest.raises(CupParseError):
        _parse(tmpdir, content)


def test_headerless_comments_and_tasks(tmpdir):
    first = _row(code="FIRST", freq="122.875")
    second = _row(code="SECOND")
    waypoints = _parse(
        tmpdir,
        "* comment\n\n" + first + "-----Related Tasks-----\n" + second,
        header="",
    )
    assert [waypoint.short_name for waypoint in waypoints] == ["FIRST"]
    assert waypoints[0].freq == 122.875


def test_file_size_cap(tmpdir, monkeypatch):
    monkeypatch.setattr(cup_module, "MAX_CUP_BYTES", 16)
    with pytest.raises(CupParseError, match="exceeds 16 bytes"):
        _parse(tmpdir, "12345678901234567", header="")
