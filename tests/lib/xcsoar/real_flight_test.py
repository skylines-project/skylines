"""Tests on recorded IGC files that hold for xcsoar 0.7.0 and upstream XCSoar."""
from __future__ import absolute_import

import os
import zipfile
from datetime import date, datetime, timedelta

import xcsoar
from flask import Flask

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch
from pytest import approx

from skylines.lib.xcsoar_ import analyse_flight, flight_path
from skylines.model import Airport, Flight, TimeZone
from tests.data import igcs


def analyse(path, date_utc):
    flight = Flight()
    flight.igc_file = igcs.simple(
        None, filename=os.path.basename(path), date_utc=date_utc
    )
    fp = flight_path(path, max_points=None)

    app = Flask(__name__)
    app.config["SKYLINES_FILES_PATH"] = os.path.dirname(path)

    # Keep the analysis independent of the database
    with app.app_context(), patch.object(
        Airport, "by_location", return_value=None
    ), patch.object(TimeZone, "by_location", return_value=None):
        assert analyse_flight(flight, fp=fp)

    return flight


def get_triangle(flight):
    return next(
        trace
        for trace in flight.traces
        if trace.contest_type == "olc_plus" and trace.trace_type == "triangle"
    )


def test_analyse_short_flight():
    flight = analyse(igcs.simple_path, date(2011, 6, 18))

    assert flight.takeoff_time == datetime(2011, 6, 18, 9, 11, 23)
    assert flight.landing_time == datetime(2011, 6, 18, 9, 15, 40)
    assert flight.olc_classic_distance == approx(7872, abs=5)
    assert flight.olc_triangle_distance == approx(4003, abs=5)
    assert flight.olc_plus_score == approx(9.07, abs=0.01)

    triangle = get_triangle(flight)
    assert triangle.duration == timedelta(seconds=142)
    assert triangle.times == sorted(triangle.times)


def test_analyse_triangle_closing_pair_regression(tmpdir):
    with zipfile.ZipFile(igcs.zip_path) as archive:
        archive.extract("792xaaa1.igc", str(tmpdir))

    flight = analyse(str(tmpdir.join("792xaaa1.igc")), date(2017, 9, 2))

    assert flight.olc_triangle_distance == approx(3685, abs=5)
    triangle = get_triangle(flight)
    assert triangle.duration == timedelta(seconds=269)
    assert triangle.times == sorted(triangle.times)


def test_analyse_flight_with_release():
    flight = analyse(igcs.hornet_path, date(2018, 4, 14))

    assert flight.takeoff_time == datetime(2018, 4, 14, 10, 13, 55)
    assert flight.scoring_start_time == datetime(2018, 4, 14, 10, 16, 51)
    assert flight.landing_time == datetime(2018, 4, 14, 13, 19, 19)
    assert flight.olc_classic_distance == approx(171246, abs=50)
    assert flight.olc_triangle_distance == approx(68997, abs=50)
    assert flight.olc_plus_score == approx(191.95, abs=0.1)

    traces = dict((trace.trace_type, trace) for trace in flight.traces)
    assert len(traces["classic"].locations) > 2
    assert len(flight._legs) > 0
    assert any(phase.start_time is not None for phase in flight._phases)


def test_reduce_two_fixes():
    fixes = flight_path(igcs.simple_path, max_points=None)[:2]
    flight = xcsoar.Flight(fixes)
    flight.reduce(threshold=0, max_points=100)

    assert len(flight.path()) == 2


def test_flight_path_with_qnh_and_reduction():
    full = flight_path(igcs.hornet_path, max_points=None, qnh=1023.25)
    reduced = flight_path(igcs.hornet_path, max_points=100, qnh=1023.25)

    assert len(full) == 2802
    assert 2 < len(reduced) <= 100
    assert reduced[0].datetime < reduced[-1].datetime
    assert full[0].location["latitude"] == approx(50.82, abs=0.01)


def test_qnh_estimated_from_elevation():
    fp = flight_path(igcs.hornet_path, max_points=None)
    flight = xcsoar.Flight([fix._replace(elevation=239) for fix in fp])
    times = flight.times()[0]
    analysis = flight.analyse(
        times["takeoff"]["time"] - timedelta(seconds=300),
        times["release"]["time"],
        times["landing"]["time"],
        times["landing"]["time"] + timedelta(seconds=300),
        full=512,
        triangle=1024,
        sprint=64,
        max_iterations=10000000,
        max_tree_size=2000000,
    )

    assert analysis["qnh"] == approx(1024, abs=3)


# The remaining tests call xcsoar the way the API views and model/airspace.py do


def test_reduce_and_encode_igc_file():
    flight = xcsoar.Flight(igcs.hornet_path)
    standard_altitudes = flight.encode()["altitude"]
    flight.setQNH(1020.5)
    assert flight.encode()["altitude"] != standard_altitudes

    flight.reduce(
        begin=datetime(2018, 4, 14, 10, 12),
        end=datetime(2018, 4, 14, 13, 21),
        num_levels=4,
        zoom_factor=4,
        threshold=0.001,
        max_points=3000,
    )

    assert 2 < len(flight.path()) < 2802
    encoded = flight.encode()
    assert encoded["locations"] and encoded["times"] and encoded["altitude"]
    assert "enl" in encoded


def test_reduce_full_time_range():
    flight = xcsoar.Flight(igcs.simple_path)
    flight.reduce(begin=datetime.min, end=datetime.max, threshold=0, max_points=10)

    assert 2 <= len(flight.path()) <= 10


def test_reduce_fix_list():
    fp = flight_path(igcs.hornet_path, max_points=None)
    flight = xcsoar.Flight([fix._replace(elevation=230) for fix in fp])
    flight.reduce(num_levels=4, zoom_factor=4, threshold=0.001)

    reduced = flight.path()
    assert 2 < len(reduced) < len(fp)
    assert all(fix[11] == 230 for fix in reduced)


def test_encode():
    fp = flight_path(igcs.simple_path, max_points=None)
    times = xcsoar.encode([fix.seconds_of_day for fix in fp], method="signed")
    points = xcsoar.encode([(50.0, 8.0), (50.01, 8.02)], floor=1e5, method="double")

    assert times.startswith("ie_AIIIIIIIIIIIIIIKIIIIKIKIIII")
    assert points == "_sdpH_oyo@o}@_|B"


def test_airspace_intrusions():
    fp = flight_path(igcs.hornet_path, max_points=None)
    corners = [(50.4, 6.3), (50.6, 6.3), (50.6, 6.6), (50.4, 6.6), (50.4, 6.3)]

    airspaces = xcsoar.Airspaces()
    airspaces.addPolygon(
        [dict(latitude=lat, longitude=lon) for lat, lon in corners],
        "123",
        "CLASSD",
        0.0,
        "MSL",
        5000.0,
        "MSL",
    )
    airspaces.optimise()

    flight = xcsoar.Flight(fp)
    flight.setQNH(1013.25)
    intrusions = airspaces.findIntrusions(flight)

    assert list(intrusions) == ["123"]
    assert intrusions["123"]
