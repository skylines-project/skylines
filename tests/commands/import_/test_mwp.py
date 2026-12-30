# -*- coding: utf-8 -*-
"""Tests for ``import mwp`` mountain-wave rows and re-import."""

import os

import click
import pytest
import shapefile
from geoalchemy2.shape import to_shape

from skylines.model import MountainWaveProject
from skylines.commands.import_.mwp import MWP, _country_code


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, None),
        ("", None),
        ("90", 90.0),
        ("N", 0),
        ("NE", 45),
        ("E", 90),
        ("SE", 135),
        ("S", 180),
        ("SW", 225),
        ("W", 270),
        ("NW", 315),
        ("NNE", 22.5),
        ("SSW", 202.5),
        ("O", 90),  # German Ost → East via O→E replace
        ("NO", 45),  # Nordost after O→E → NE
        ("XYZ", None),
    ],
)
def test_parse_wind_direction(raw, expected):
    assert MWP().parse_wind_direction(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("DEU", "DE"),
        ("AUT", "AT"),
        ("CHE", "CH"),
        ("de", "DE"),
        ("", None),
        ("Germany", None),
    ],
)
def test_country_code_fits_two_character_column(raw, expected):
    assert _country_code(raw) == expected


def _remove_shapefile(path):
    base, _ext = os.path.splitext(path)
    for suffix in (".shp", ".shx", ".dbf", ".cpg", ".CPG"):
        component = base + suffix
        if os.path.exists(component):
            os.remove(component)


def _write_shapefiles(center_path, extend_path, name="Föhnwelle", encoding="latin-1"):
    _remove_shapefile(center_path)
    _remove_shapefile(extend_path)

    with shapefile.Writer(
        center_path, encoding=encoding, shapeType=shapefile.POINT
    ) as center:
        for field_name, field_type in [
            ("name", "C"),
            ("country", "C"),
            ("verticalve", "N"),
            ("synoptical", "C"),
            ("mainwinddi", "C"),
            ("additional", "C"),
            ("source", "C"),
            ("remark1", "C"),
            ("remark2", "C"),
            ("orientatio", "N"),
            ("rotorheigh", "C"),
        ]:
            if field_type == "C":
                center.field(field_name, field_type, size=80)
            else:
                center.field(field_name, field_type, size=24, decimal=15)
        center.point(10.0, 47.0)
        center.record(
            name,
            "DEU",
            3.5,
            "SW Foehn",
            "SW",
            "extra",
            "test",
            "r1",
            "r2",
            45.0,
            "2000m",
        )

    with shapefile.Writer(
        extend_path, encoding=encoding, shapeType=shapefile.POLYLINE
    ) as extend:
        extend.field("shape_leng", "N", size=24, decimal=15)
        extend.line([[[9.9, 46.9], [10.1, 47.1]]])
        extend.record(20000.0)


def _assert_imported_wave(wave):
    assert wave.name == "Föhnwelle"
    # The shapefile stores ISO 3166-1 alpha-3; country_code holds two characters.
    assert wave.country_code == "DE"
    assert wave.vertical == 3.5
    assert wave.synoptical == "SW Foehn"
    assert wave.main_wind_direction == "SW"
    assert wave.additional == "extra"
    assert wave.source == "test"
    assert wave.remark1 == "r1"
    assert wave.remark2 == "r2"
    assert wave.orientation == 45.0
    assert wave.rotor_height == "2000m"
    assert wave.weather_dir == 225
    assert wave.axis_length == 20000.0
    assert to_shape(wave.location).wkt == "POINT (10 47)"
    assert to_shape(wave.axis).wkt == "LINESTRING (9.9 46.9, 10.1 47.1)"
    assert len(list(to_shape(wave.ellipse).coords)) == 50


def test_mwp_import_stores_fields_and_reimport_replaces(db_session, app, tmpdir):
    center = str(tmpdir.join("center.shp"))
    extend = str(tmpdir.join("extend.shp"))
    _write_shapefiles(center, extend, name="Föhnwelle")

    with app.app_context():
        MWP().run(center, extend)

    _assert_imported_wave(MountainWaveProject.query().one())

    _write_shapefiles(center, extend, name="Replacement")
    with app.app_context():
        MWP().run(center, extend)

    waves = MountainWaveProject.query().all()
    assert len(waves) == 1
    assert waves[0].name == "Replacement"


def test_mwp_import_reads_utf8_shapefile_with_cpg(db_session, app, tmpdir):
    center = str(tmpdir.join("center.shp"))
    extend = str(tmpdir.join("extend.shp"))
    _write_shapefiles(center, extend, name="Föhnwelle", encoding="utf-8")
    for path in (center, extend):
        with open(os.path.splitext(path)[0] + ".cpg", "wb") as cpg_file:
            cpg_file.write(b"UTF-8")

    with app.app_context():
        MWP().run(center, extend)

    _assert_imported_wave(MountainWaveProject.query().one())


def test_mwp_unreadable_file_keeps_old_rows(db_session, app, tmpdir):
    center = str(tmpdir.join("center.shp"))
    extend = str(tmpdir.join("extend.shp"))
    _write_shapefiles(center, extend, name="Föhnwelle")

    with app.app_context():
        MWP().run(center, extend)

    missing = str(tmpdir.join("missing.shp"))
    with app.app_context():
        with pytest.raises(click.ClickException):
            MWP().run(missing, extend)

    wave = MountainWaveProject.query().one()
    assert wave.name == "Föhnwelle"
