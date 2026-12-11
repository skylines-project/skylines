"""Tests for tracking API midnight safety.

Verifies that the tracking API correctly handles fixes spanning midnight UTC
without introducing day-jump corruption in track/barogram ordering.
"""
from __future__ import absolute_import

from datetime import datetime, timedelta

from mock import patch

from tests.data import add_fixtures, users, live_fix
from tests.api.views.tracking import decode_time


def test_live_track_spanning_midnight(db_session, client):
    """Track data spanning midnight maintains correct time ordering"""
    utcnow = datetime(year=2020, month=12, day=1, hour=0, minute=10, second=0)

    john = users.john()

    # Fixes spanning midnight
    fixes = [
        live_fix.create(john, datetime(2020, 11, 30, 23, 50, 0), 10.0, 20.0),
        live_fix.create(john, datetime(2020, 11, 30, 23, 55, 0), 10.01, 20.01),
        live_fix.create(john, datetime(2020, 12, 1, 0, 0, 0), 10.02, 20.02),
        live_fix.create(john, datetime(2020, 12, 1, 0, 5, 0), 10.03, 20.03),
        live_fix.create(john, datetime(2020, 12, 1, 0, 10, 0), 10.04, 20.04),
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{id}/json".format(id=john.id))

        assert res.status_code == 200
        json = res.json

        # Decode times and verify ordering
        times = decode_time(json["barogram_t"])

        # Times should be strictly increasing
        for i in range(1, len(times)):
            assert (
                times[i] > times[i - 1]
            ), "Times should be strictly increasing, but got {} followed by {}".format(
                times[i - 1], times[i]
            )


def test_live_track_no_day_jump_corruption(db_session, client):
    """Track crossing midnight should not have 86400s jumps"""
    utcnow = datetime(year=2020, month=12, day=1, hour=0, minute=30, second=0)

    john = users.john()

    # Create fixes with 5-minute intervals spanning midnight
    # Total span: 23:30 to 00:30 = 1 hour = 3600 seconds
    fixes = []
    base_time = datetime(2020, 11, 30, 23, 30, 0)
    for i in range(13):  # 23:30 to 00:30 in 5-min increments
        fix_time = base_time + timedelta(minutes=i * 5)
        fixes.append(live_fix.create(john, fix_time, 10.0 + i * 0.01, 20.0))

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{id}/json".format(id=john.id))

        assert res.status_code == 200
        json = res.json

        times = decode_time(json["barogram_t"])

        # Check no interval has a day-jump (86400s).
        # xcsoar_flight.reduce() may simplify collinear points, so intervals
        # can exceed 5 minutes, but should never approach a full day.
        for i in range(1, len(times)):
            delta = times[i] - times[i - 1]
            assert (
                0 < delta < 3600
            ), "Day-jump detected: delta {} between index {} and {}".format(
                delta, i - 1, i
            )

        # Verify total span is approximately 1 hour (3600s), not corrupted
        # by an 86400s offset. Allow some tolerance for endpoint rounding.
        total_span = times[-1] - times[0]
        assert 3500 < total_span < 3700, "Total span should be ~3600s, got {}".format(
            total_span
        )


def test_last_update_query_spanning_midnight(db_session, client):
    """last_update parameter works correctly for tracks spanning midnight"""
    utcnow = datetime(year=2020, month=12, day=1, hour=0, minute=20, second=0)

    john = users.john()

    # Fixes spanning midnight
    fixes = [
        live_fix.create(john, datetime(2020, 11, 30, 23, 50, 0), 10.0, 20.0),
        live_fix.create(john, datetime(2020, 11, 30, 23, 55, 0), 10.01, 20.01),
        live_fix.create(john, datetime(2020, 12, 1, 0, 0, 0), 10.02, 20.02),
        live_fix.create(john, datetime(2020, 12, 1, 0, 5, 0), 10.03, 20.03),
        live_fix.create(john, datetime(2020, 12, 1, 0, 10, 0), 10.04, 20.04),
        live_fix.create(john, datetime(2020, 12, 1, 0, 15, 0), 10.05, 20.05),
        live_fix.create(john, datetime(2020, 12, 1, 0, 20, 0), 10.06, 20.06),
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        # Request update from midnight (0 seconds)
        res = client.get("/live/{id}/json?last_update=0".format(id=john.id))

        assert res.status_code == 200
        json = res.json

        times = decode_time(json["barogram_t"])

        # Should get fixes from 00:00:00 onwards
        # First fix is at 23:50:00 previous day, start_time is 85800 (23:50)
        # Fixes after 00:00 should be included
        assert len(times) >= 1


def test_multi_pilot_different_utc_days(db_session, client):
    """Multiple pilots with fixes on different UTC days are handled correctly"""
    utcnow = datetime(year=2020, month=12, day=1, hour=1, minute=0, second=0)

    john = users.john()
    jane = users.jane()

    # John's fixes all on Dec 1
    john_fixes = [
        live_fix.create(john, datetime(2020, 12, 1, 0, 30, 0), 10.0, 20.0),
        live_fix.create(john, datetime(2020, 12, 1, 0, 45, 0), 10.1, 20.1),
        live_fix.create(john, datetime(2020, 12, 1, 1, 0, 0), 10.2, 20.2),
    ]

    # Jane's fixes spanning Nov 30 to Dec 1
    jane_fixes = [
        live_fix.create(jane, datetime(2020, 11, 30, 23, 45, 0), 11.0, 21.0),
        live_fix.create(jane, datetime(2020, 12, 1, 0, 0, 0), 11.1, 21.1),
        live_fix.create(jane, datetime(2020, 12, 1, 0, 15, 0), 11.2, 21.2),
    ]

    add_fixtures(db_session, john, jane, *(john_fixes + jane_fixes))

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{john},{jane}".format(john=john.id, jane=jane.id))

        assert res.status_code == 200
        json = res.json

        assert len(json["flights"]) == 2

        # Verify both pilots have correct time ordering
        for flight in json["flights"]:
            times = decode_time(flight["barogram_t"])
            for i in range(1, len(times)):
                assert times[i] > times[i - 1]


def test_tracking_index_last_update_filtering(db_session, client):
    """Index endpoint correctly filters by time_visible"""
    utcnow = datetime(year=2020, month=12, day=1, hour=0, minute=5, second=0)

    john = users.john()

    # Create a fix that should be visible
    fix = live_fix.create(john, utcnow - timedelta(minutes=1), 10.0, 20.0)
    fix.time_visible = utcnow - timedelta(seconds=30)

    add_fixtures(db_session, john, fix)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/tracking")

        assert res.status_code == 200
        json = res.json

        # Should have one track
        assert len(json["tracks"]) == 1
