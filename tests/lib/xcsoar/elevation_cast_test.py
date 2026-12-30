"""get_elevation() must store ints so xcsoar.Flight() accepts them on Python 3."""
from __future__ import absolute_import

from collections import namedtuple
from datetime import datetime

import xcsoar

try:
    from unittest.mock import MagicMock, patch
except ImportError:
    from mock import MagicMock, patch
from sqlalchemy.sql.expression import true

from skylines.lib.xcsoar_ import FlightPathFix
from skylines.lib.xcsoar_.flightpath import get_elevation

ElevationRow = namedtuple("ElevationRow", ["location_id", "elevation"])


def _fix(seconds_of_day):
    return (
        datetime(2011, 6, 18, 9, 0, 0),
        seconds_of_day,
        {"latitude": 50.82, "longitude": 6.18},
        500,
        480,
        None,
        None,
        0,
        None,
        None,
        8,
        None,
    )


def test_get_elevation_casts_float_elevations_for_xcsoar():
    # Five fixes, shortener=1. Mock rows at location_ids 1 and 5 with floats
    # so interpolation fills indices 0..3 and the last assignment fills index 4.
    # Values: 3.8, 0.8, -2.2, -5.2, -8.2 -- int() truncates toward zero.
    fixes = [_fix(32400 + i) for i in range(5)]
    rows = [
        ElevationRow(location_id=1, elevation=3.8),
        ElevationRow(location_id=5, elevation=-8.2),
    ]

    # and_() needs real SQL expressions; only the DB query itself is mocked.
    cte = MagicMock()
    cte.c.locations.intersects.return_value = true()
    cte.c.location.geom.intersects.return_value = true()

    cte_query = MagicMock()
    cte_query.cte.return_value = cte

    result_query = MagicMock()
    result_query.filter.return_value.all.return_value = rows

    with patch("skylines.lib.xcsoar_.flightpath.db") as mock_db:
        mock_db.session.query.side_effect = [cte_query, result_query]
        result = get_elevation(fixes)

    assert [fix[11] for fix in result] == [3, 0, -2, -5, -8]
    assert all(type(fix[11]) is int for fix in result)

    # SystemError on Python 3 if any elevation were still a float
    flight = xcsoar.Flight([FlightPathFix(*fix) for fix in result])
    assert len(flight.path()) == 5
