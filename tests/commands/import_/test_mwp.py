# -*- coding: utf-8 -*-
"""Tests for ``import mwp`` mountain-wave rows and re-import."""

from __future__ import absolute_import

import os

import pytest
from geoalchemy2.shape import to_shape

from skylines.model import MountainWaveProject
from skylines.commands.import_.mwp import MWP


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


def _write_shapefiles(center_path, extend_path, name="Föhnwelle"):
    from osgeo import ogr

    drv = ogr.GetDriverByName("ESRI Shapefile")
    for path in (center_path, extend_path):
        if os.path.exists(path):
            drv.DeleteDataSource(path)

    ds = drv.CreateDataSource(center_path)
    layer = ds.CreateLayer("center", geom_type=ogr.wkbPoint)
    for field_name, field_type in [
        ("name", ogr.OFTString),
        ("country", ogr.OFTString),
        ("verticalve", ogr.OFTReal),
        ("synoptical", ogr.OFTString),
        ("mainwinddi", ogr.OFTString),
        ("additional", ogr.OFTString),
        ("source", ogr.OFTString),
        ("remark1", ogr.OFTString),
        ("remark2", ogr.OFTString),
        ("orientatio", ogr.OFTReal),
        ("rotorheigh", ogr.OFTString),
    ]:
        field = ogr.FieldDefn(field_name, field_type)
        if field_type == ogr.OFTString:
            field.SetWidth(80)
        layer.CreateField(field)

    feat = ogr.Feature(layer.GetLayerDefn())
    feat.SetField("name", name)
    feat.SetField("country", "DE")
    feat.SetField("verticalve", 3.5)
    feat.SetField("synoptical", "SW Foehn")
    feat.SetField("mainwinddi", "SW")
    feat.SetField("additional", "extra")
    feat.SetField("source", "test")
    feat.SetField("remark1", "r1")
    feat.SetField("remark2", "r2")
    feat.SetField("orientatio", 45.0)
    feat.SetField("rotorheigh", "2000m")
    point = ogr.Geometry(ogr.wkbPoint)
    point.AddPoint(10.0, 47.0)
    feat.SetGeometry(point)
    layer.CreateFeature(feat)
    ds = None

    ds = drv.CreateDataSource(extend_path)
    layer = ds.CreateLayer("extend", geom_type=ogr.wkbLineString)
    layer.CreateField(ogr.FieldDefn("shape_leng", ogr.OFTReal))
    feat = ogr.Feature(layer.GetLayerDefn())
    feat.SetField("shape_leng", 20000.0)
    line = ogr.Geometry(ogr.wkbLineString)
    line.AddPoint(9.9, 46.9)
    line.AddPoint(10.1, 47.1)
    feat.SetGeometry(line)
    layer.CreateFeature(feat)
    ds = None


def test_mwp_import_stores_fields_and_reimport_replaces(db_session, app, tmpdir):
    center = str(tmpdir.join("center.shp"))
    extend = str(tmpdir.join("extend.shp"))
    _write_shapefiles(center, extend, name="Föhnwelle")

    with app.app_context():
        MWP().run(center, extend)

    wave = MountainWaveProject.query().one()
    assert wave.name == u"Föhnwelle"
    # https://github.com/skylines-project/skylines/issues/2788
    assert wave.country_code is None
    assert wave.vertical is None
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

    _write_shapefiles(center, extend, name="Replacement")
    with app.app_context():
        MWP().run(center, extend)

    waves = MountainWaveProject.query().all()
    assert len(waves) == 1
    assert waves[0].name == u"Replacement"
