"""Tests for tracking API midnight safety.

Verifies that the tracking API correctly handles fixes spanning midnight UTC
without introducing day-jump corruption in track/barogram ordering.
"""
from __future__ import absolute_import

from datetime import datetime, timedelta

try:
    from unittest.mock import patch
except ImportError:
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
                0 < delta < 43200
            ), "Day-jump detected: delta {} between index {} and {}".format(
                delta, i - 1, i
            )

        # Key assertion: no 86400s day-jump corruption.
        # xcsoar.Flight.reduce() may reduce point count significantly, but
        # the returned times should not have an 86400s offset from corruption.
        total_span = times[-1] - times[0]
        assert total_span < 43200, "Total span corrupted by day-jump: {}".format(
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


def test_last_update_omitted_afternoon_flight(db_session, client):
    """Omitting last_update returns all fixes for an afternoon UTC flight

    Regression test for bug where last_update defaulted to 0 instead of None.
    With the broken code (default=0):
    - start_time = 64800 (18:00 UTC)
    - delta = (0 - 64800) % 86400 = 21600
    - Filter: fixes >= start_fix.time + 6h, truncating the entire flight (404)

    With the fix (default=None), no filter is applied and all fixes return.
    """
    utcnow = datetime(year=2020, month=12, day=1, hour=20, minute=0, second=0)

    john = users.john()

    # Flight starting at 18:00 UTC (afternoon, same day)
    fixes = [
        live_fix.create(john, datetime(2020, 12, 1, 18, 0, 0), 10.0, 20.0),
        live_fix.create(john, datetime(2020, 12, 1, 18, 15, 0), 10.01, 20.01),
        live_fix.create(john, datetime(2020, 12, 1, 18, 30, 0), 10.02, 20.02),
        live_fix.create(john, datetime(2020, 12, 1, 18, 45, 0), 10.03, 20.03),
        live_fix.create(john, datetime(2020, 12, 1, 19, 0, 0), 10.04, 20.04),
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        # Request WITHOUT last_update parameter - should return all fixes
        res = client.get("/live/{id}/json".format(id=john.id))

        assert res.status_code == 200, "Should not 404 for omitted last_update"
        json = res.json

        times = decode_time(json["barogram_t"])

        # All 5 fixes should be returned
        assert len(times) == 5, "Expected all 5 fixes, got {}".format(len(times))

        # First time should be 64800 (18:00 UTC)
        assert times[0] == 64800, "First time should be 64800 (18:00), got {}".format(
            times[0]
        )


def test_last_update_zero_explicit(db_session, client):
    """last_update=0 should be treated as a valid filter value, not falsy

    The key bug was: `if last_update:` treated 0 as falsy, returning all fixes
    instead of filtering. The fix uses `if last_update is not None:`.

    With the modular arithmetic fix for a flight starting at 23:55:
    - start_time = 86100 (23:55:00)
    - delta = (0 - 86100) % 86400 = 300
    - Filter: fixes >= start_fix.time + 300s = 00:00

    So last_update=0 filters out the pre-midnight fix (23:55) and returns
    only post-midnight fixes (00:00, 00:05, 00:10).
    """
    utcnow = datetime(year=2020, month=12, day=1, hour=0, minute=10, second=0)

    john = users.john()

    # Fixes: one before midnight, several after.
    # Use non-collinear coords so xcsoar.Flight.reduce() keeps all 4 points.
    fixes = [
        live_fix.create(john, datetime(2020, 11, 30, 23, 55, 0), 10.0, 20.0),
        live_fix.create(john, datetime(2020, 12, 1, 0, 0, 0), 10.1, 20.0),
        live_fix.create(john, datetime(2020, 12, 1, 0, 5, 0), 10.1, 20.1),
        live_fix.create(john, datetime(2020, 12, 1, 0, 10, 0), 10.0, 20.1),
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        # Get all fixes without last_update filter
        res_all = client.get("/live/{id}/json".format(id=john.id))
        assert res_all.status_code == 200
        times_all = decode_time(res_all.json["barogram_t"])

        # Get filtered fixes with last_update=0
        res_filtered = client.get("/live/{id}/json?last_update=0".format(id=john.id))
        assert res_filtered.status_code == 200
        times_filtered = decode_time(res_filtered.json["barogram_t"])

        # All fixes should include pre-midnight (23:55 = 86100)
        assert times_all[0] == 86100, "First time without filter should be 86100"
        assert len(times_all) >= 3, "Should have at least 3 fixes without filter"

        # Filtered should exclude pre-midnight fix (23:55) since delta=300
        # means filter starts at 00:00, returning only 00:00, 00:05, 00:10
        # start_time=86100, delta=(0-86100)%86400=300
        # Filter: time >= 23:55 + 300s = 00:00
        assert 86100 not in times_filtered, "23:55 should be excluded"
        assert len(times_filtered) >= 1, "last_update=0 should return fixes"

        # Verify times are strictly increasing (no corruption)
        for i in range(1, len(times_filtered)):
            assert times_filtered[i] > times_filtered[i - 1]


def test_last_update_rollover_12h_window_shift(db_session, client):
    """12h window rolling past midnight with stale last_update resolves correctly

    Scenario:
    - 'Now' is Day 2 at 02:00
    - 12h window starts at Day 1 14:00, but pilot only has fixes from 00:30 Day 2
    - start_fix is Day 2 00:30, so start_time = 1800
    - Client has stale last_update = 90000 (Day 2 01:00 in old Day 1 epoch)
    - delta = (90000 - 1800) % 86400 = 1800 (correctly resolves to Day 2 01:00)
    - Should return fixes from 01:00 onwards
    """
    utcnow = datetime(year=2020, month=12, day=2, hour=2, minute=0, second=0)

    john = users.john()

    # Fixes from Day 2 00:30 to 02:00 (all within 12h window from 14:00 Day 1)
    fixes = [
        live_fix.create(john, datetime(2020, 12, 2, 0, 30, 0), 10.0, 20.0),  # start
        live_fix.create(john, datetime(2020, 12, 2, 0, 45, 0), 10.01, 20.01),
        live_fix.create(john, datetime(2020, 12, 2, 1, 0, 0), 10.02, 20.02),  # target
        live_fix.create(john, datetime(2020, 12, 2, 1, 15, 0), 10.03, 20.03),
        live_fix.create(john, datetime(2020, 12, 2, 1, 30, 0), 10.04, 20.04),
        live_fix.create(john, datetime(2020, 12, 2, 1, 45, 0), 10.05, 20.05),
        live_fix.create(john, datetime(2020, 12, 2, 2, 0, 0), 10.06, 20.06),
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        # Stale last_update from old epoch: 90000 = Day 2 01:00 in Day 1's epoch
        # (25 hours = 90000 seconds from Day 1 00:00)
        stale_last_update = 90000

        res = client.get(
            "/live/{id}/json?last_update={lu}".format(id=john.id, lu=stale_last_update)
        )

        assert res.status_code == 200
        json = res.json

        times = decode_time(json["barogram_t"])

        # start_time = 1800 (00:30)
        # delta = (90000 - 1800) % 86400 = 88200 % 86400 = 1800
        # Filter: fixes >= 00:30 + 1800s = 01:00
        # Should get fixes at 01:00, 01:15, 01:30, 01:45, 02:00 (5 fixes)
        assert len(times) == 5, "Expected 5 fixes from 01:00 onwards, got {}".format(
            len(times)
        )
        # First time should be 3600 (01:00 in track epoch starting at 1800)
        # Actually: start_time=1800, fix at 01:00 is 1800 + 1800 = 3600
        assert times[0] == 3600, "First time should be 3600 (01:00), got {}".format(
            times[0]
        )

        # Verify no day-jump corruption
        for i in range(1, len(times)):
            delta = times[i] - times[i - 1]
            assert delta < 86400, "Day-jump detected: delta {} at index {}".format(
                delta, i
            )


def test_last_update_older_than_start_fix(db_session, client):
    """last_update older than start_fix returns all fixes from start

    Scenario:
    - start_fix is Day 2 02:00 (start_time = 7200)
    - Client has last_update = 90000 (Day 2 01:00 in old epoch, before start_fix)
    - delta = (90000 - 7200) % 86400 = 82800, > 43200, so delta -= 86400 = -3600
    - Negative delta means return all fixes from start_fix onwards
    """
    utcnow = datetime(year=2020, month=12, day=2, hour=3, minute=0, second=0)

    john = users.john()

    # Fixes from Day 2 02:00 onwards
    fixes = [
        live_fix.create(john, datetime(2020, 12, 2, 2, 0, 0), 10.0, 20.0),  # start
        live_fix.create(john, datetime(2020, 12, 2, 2, 15, 0), 10.01, 20.01),
        live_fix.create(john, datetime(2020, 12, 2, 2, 30, 0), 10.02, 20.02),
        live_fix.create(john, datetime(2020, 12, 2, 2, 45, 0), 10.03, 20.03),
        live_fix.create(john, datetime(2020, 12, 2, 3, 0, 0), 10.04, 20.04),
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        # last_update = 90000 is Day 2 01:00 in old epoch, which is before
        # start_fix (02:00). Should return all fixes.
        old_last_update = 90000

        res = client.get(
            "/live/{id}/json?last_update={lu}".format(id=john.id, lu=old_last_update)
        )

        assert res.status_code == 200
        json = res.json

        times = decode_time(json["barogram_t"])

        # start_time = 7200 (02:00)
        # delta = (90000 - 7200) % 86400 = 82800, > 43200
        # delta -= 86400 = -3600 (negative, so filter is in the past)
        # Should return all 5 fixes
        assert len(times) == 5, "Expected all 5 fixes, got {}".format(len(times))
        # First time should be 7200 (02:00)
        assert times[0] == 7200, "First time should be 7200 (02:00), got {}".format(
            times[0]
        )


def test_multi_pilot_cross_midnight_alignment(db_session, client):
    """Multi-pilot tracks crossing midnight have internally consistent times"""
    utcnow = datetime(year=2020, month=12, day=1, hour=1, minute=0, second=0)

    john = users.john()
    jane = users.jane()

    # John started before midnight, flew through
    john_fixes = [
        live_fix.create(john, datetime(2020, 11, 30, 23, 30, 0), 10.0, 20.0),
        live_fix.create(john, datetime(2020, 11, 30, 23, 45, 0), 10.1, 20.1),
        live_fix.create(john, datetime(2020, 12, 1, 0, 0, 0), 10.2, 20.2),
        live_fix.create(john, datetime(2020, 12, 1, 0, 15, 0), 10.3, 20.3),
        live_fix.create(john, datetime(2020, 12, 1, 0, 30, 0), 10.4, 20.4),
    ]

    # Jane started after midnight
    jane_fixes = [
        live_fix.create(jane, datetime(2020, 12, 1, 0, 0, 0), 11.0, 21.0),
        live_fix.create(jane, datetime(2020, 12, 1, 0, 15, 0), 11.1, 21.1),
        live_fix.create(jane, datetime(2020, 12, 1, 0, 30, 0), 11.2, 21.2),
    ]

    add_fixtures(db_session, john, jane, *(john_fixes + jane_fixes))

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{john},{jane}".format(john=john.id, jane=jane.id))

        assert res.status_code == 200
        json = res.json

        assert len(json["flights"]) == 2

        # Find John's and Jane's flights
        john_flight = next(f for f in json["flights"] if f["sfid"] == john.id)
        jane_flight = next(f for f in json["flights"] if f["sfid"] == jane.id)

        john_times = decode_time(john_flight["barogram_t"])
        jane_times = decode_time(jane_flight["barogram_t"])

        # Both should have internally consistent, increasing times
        for times in [john_times, jane_times]:
            for i in range(1, len(times)):
                assert times[i] > times[i - 1]

        # Key assertion: neither pilot should have day-jump corruption.
        # xcsoar.Flight.reduce() may reduce point count, so we don't check
        # exact spans, just that they're reasonable (< 12h = 43200s).
        john_span = john_times[-1] - john_times[0]
        assert john_span < 43200, "John's span corrupted: {}".format(john_span)

        jane_span = jane_times[-1] - jane_times[0]
        assert jane_span < 43200, "Jane's span corrupted: {}".format(jane_span)
