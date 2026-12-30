"""Tests for xcsoar analysis module"""
from __future__ import absolute_import

from datetime import date, datetime

try:
    from unittest.mock import Mock
except ImportError:
    from mock import Mock

from skylines.lib.xcsoar_.analysis import read_time_of_day, save_phases
from skylines.model.flight_phase import FlightPhase


def _circling_perf(fraction):
    return {
        "fraction": fraction,
        "alt_diff": 100,
        "duration": 60,
        "vario": 1.5,
        "count": 2,
    }


def _cruise_perf(fraction):
    return {
        "fraction": fraction,
        "alt_diff": -50,
        "duration": 120,
        "distance": 10000,
        "speed": 40.0,
        "vario": -0.5,
        "glide_rate": 20.0,
        "count": 3,
    }


def test_save_phases_rounds_fraction_half_up():
    """Exact halves round away from zero so circling/cruise stay as today"""

    class FakeFlight(object):
        def __init__(self):
            self._phases = []

        def delete_phases(self):
            self._phases = []

    flight = FakeFlight()
    root = {
        "phases": [],
        "performance": {
            "circling_total": _circling_perf(0.125),
            "circling_left": _circling_perf(0.4),
            "circling_right": _circling_perf(0.3),
            "circling_mixed": _circling_perf(0.175),
            "cruise_total": _cruise_perf(0.125),
        },
    }

    save_phases(root, flight)

    circling = {
        p.circling_direction: p
        for p in flight._phases
        if p.phase_type == FlightPhase.PT_CIRCLING
    }
    cruise = [p for p in flight._phases if p.phase_type == FlightPhase.PT_CRUISE]

    assert circling[FlightPhase.CD_TOTAL].fraction == 13
    assert circling[FlightPhase.CD_LEFT].fraction == 40
    assert circling[FlightPhase.CD_RIGHT].fraction == 30
    assert circling[FlightPhase.CD_MIXED].fraction == 18
    assert len(cruise) == 1
    assert cruise[0].fraction == 13


def test_read_time_of_day_uses_igc_date_utc():
    """read_time_of_day should anchor to IGC file's date_utc when available"""
    turnpoint = {"time": 3600}  # 01:00:00

    # Mock flight with igc_file.date_utc on Day 1
    flight = Mock()
    flight.igc_file = Mock()
    flight.igc_file.date_utc = date(2020, 12, 1)
    flight.takeoff_time = datetime(2020, 12, 2, 0, 30, 0)  # Day 2 (after midnight)

    result = read_time_of_day(turnpoint, flight)

    # Should anchor to igc_file.date_utc (Day 1), not takeoff_time.date() (Day 2)
    assert result == datetime(2020, 12, 1, 1, 0, 0)


def test_read_time_of_day_fallback_to_takeoff_date():
    """read_time_of_day falls back to takeoff_time.date() when no IGC file"""
    turnpoint = {"time": 3600}  # 01:00:00

    # Mock flight without igc_file
    flight = Mock()
    flight.igc_file = None
    flight.takeoff_time = datetime(2020, 12, 2, 0, 30, 0)

    result = read_time_of_day(turnpoint, flight)

    # Should fallback to takeoff_time.date()
    assert result == datetime(2020, 12, 2, 1, 0, 0)


def test_read_time_of_day_cross_midnight_turnpoint():
    """Turnpoint time >= 86400 should correctly wrap to next day

    Scenario: IGC file logged on Day 1, turnpoint at 90000s (Day 2 01:00:00)
    Without the fix using igc_file.date_utc, if takeoff was Day 2, the
    result would be Day 3.
    """
    turnpoint = {"time": 90000}  # 25:00:00 = Day 2 01:00:00

    # IGC file logged starting Day 1
    flight = Mock()
    flight.igc_file = Mock()
    flight.igc_file.date_utc = date(2020, 12, 1)
    # Takeoff happened after midnight (Day 2)
    flight.takeoff_time = datetime(2020, 12, 2, 0, 15, 0)

    result = read_time_of_day(turnpoint, flight)

    # Should be Day 2 01:00:00 (not Day 3)
    assert result == datetime(2020, 12, 2, 1, 0, 0)


def test_read_time_of_day_missing_time():
    """read_time_of_day returns None when turnpoint has no time"""
    turnpoint = {"location": {"latitude": 10.0, "longitude": 20.0}}

    flight = Mock()
    flight.igc_file = Mock()
    flight.igc_file.date_utc = date(2020, 12, 1)
    flight.takeoff_time = datetime(2020, 12, 1, 8, 0, 0)

    result = read_time_of_day(turnpoint, flight)

    assert result is None


def test_read_time_of_day_igc_date_utc_none():
    """read_time_of_day falls back when igc_file exists but date_utc is None"""
    turnpoint = {"time": 3600}

    flight = Mock()
    flight.igc_file = Mock()
    flight.igc_file.date_utc = None
    flight.takeoff_time = datetime(2020, 12, 2, 8, 0, 0)

    result = read_time_of_day(turnpoint, flight)

    # Should fallback to takeoff_time.date()
    assert result == datetime(2020, 12, 2, 1, 0, 0)
