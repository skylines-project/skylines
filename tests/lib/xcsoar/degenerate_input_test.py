"""Regression tests for #2638: xcsoar.Flight.reduce() segfault on degenerate inputs.

Unit tests that verify run_flight_path() handles empty and degenerate fix inputs
gracefully without crashing the xcsoar.so C++ extension.

Validated against xcsoar==0.7.0:
- 0 fixes: SIGSEGV (exit 139)
- 1 fix: OK (exit 0)
"""
import os
import xcsoar
from datetime import datetime

from skylines.lib.xcsoar_.flightpath import run_flight_path
from skylines.lib.xcsoar_ import FlightPathFix


TESTS_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


def test_run_flight_path_empty_igc():
    """run_flight_path() with 0-fix IGC returns empty list, not crash."""
    path = os.path.join(TESTS_DATA_DIR, "empty.igc")
    result = run_flight_path(path, max_points=100)
    assert result == []


def test_run_flight_path_single_fix_igc():
    """run_flight_path() with 1-fix IGC returns single fix, not crash."""
    path = os.path.join(TESTS_DATA_DIR, "single_fix.igc")
    result = run_flight_path(path, max_points=100)
    assert len(result) == 1


def test_run_flight_path_normal_igc():
    """run_flight_path() with normal IGC reduces fixes."""
    path = os.path.join(TESTS_DATA_DIR, "simple.igc")
    result = run_flight_path(path, max_points=10)
    assert len(result) >= 2
    assert len(result) <= 10


def test_xcsoar_flight_empty_list():
    """xcsoar.Flight with empty fix list has 0 fixes.

    Without guard: xcsoar.Flight([]).reduce() segfaults (SIGSEGV).
    """
    flight = xcsoar.Flight([])
    fixes = flight.path()
    assert len(fixes) == 0


def test_xcsoar_flight_single_fix_list():
    """xcsoar.Flight with single fix has 1 fix and does not crash on reduce."""
    fix = FlightPathFix(
        datetime=datetime(2026, 6, 11, 12, 0, 0),
        seconds_of_day=43200,
        location={"latitude": 50.0, "longitude": 8.0},
        gps_altitude=500,
        pressure_altitude=500,
        groundspeed=0,
        siu=8,
    )
    flight = xcsoar.Flight([fix])
    fixes = flight.path()
    assert len(fixes) == 1
    # 1-fix reduce() does NOT crash (tested against xcsoar==0.7.0)
    flight.reduce(threshold=0, max_points=100)
    assert len(flight.path()) == 1
