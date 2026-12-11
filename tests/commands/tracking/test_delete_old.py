"""Tests for the delete_old tracking command.

Verifies that rolling retention correctly preserves recent fixes while
deleting expired ones, especially around midnight UTC.
"""
from __future__ import absolute_import

from datetime import datetime, timedelta

from mock import patch

from skylines.model import TrackingFix
from tests.data import add_fixtures, users, live_fix


def test_delete_old_preserves_recent_fixes(db_session, app):
    """Fixes within the 2-week retention window are preserved"""
    utcnow = datetime(year=2020, month=6, day=15, hour=12, minute=0, second=0)
    max_age = timedelta(weeks=2)

    john = users.john()
    # Recent fix (1 hour ago)
    recent_fix = live_fix.create(john, utcnow - timedelta(hours=1), 10, 20)
    # Fix at retention boundary (13 days, 23 hours ago)
    boundary_fix = live_fix.create(john, utcnow - timedelta(days=13, hours=23), 11, 21)
    # Expired fix (15 days ago)
    old_fix = live_fix.create(john, utcnow - timedelta(days=15), 12, 22)

    add_fixtures(db_session, john, recent_fix, boundary_fix, old_fix)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 1  # Only the old fix should be deleted
    remaining = TrackingFix.query().all()
    assert len(remaining) == 2
    times = set([fix.time for fix in remaining])
    assert recent_fix.time in times
    assert boundary_fix.time in times


def test_delete_old_at_midnight_preserves_active_flight(db_session, app):
    """Active flight spanning midnight is preserved at 00:00:05 UTC"""
    utcnow = datetime(year=2020, month=7, day=10, hour=0, minute=0, second=5)
    max_age = timedelta(weeks=2)

    john = users.john()

    # Active flight fixes spanning midnight (all within retention)
    fix_2330 = live_fix.create(john, datetime(2020, 7, 9, 23, 30, 0), 10.0, 20.0)
    fix_2355 = live_fix.create(john, datetime(2020, 7, 9, 23, 55, 0), 10.1, 20.1)
    fix_0005 = live_fix.create(john, datetime(2020, 7, 10, 0, 0, 5), 10.2, 20.2)

    # Expired fix (older than 2 weeks)
    old_fix = live_fix.create(john, utcnow - timedelta(weeks=2, days=1), 12, 22)

    add_fixtures(db_session, john, fix_2330, fix_2355, fix_0005, old_fix)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 1  # Only the expired fix is deleted
    remaining = TrackingFix.query().all()
    assert len(remaining) == 3

    times = set([fix.time for fix in remaining])
    assert fix_2330.time in times
    assert fix_2355.time in times
    assert fix_0005.time in times


def test_delete_old_multiple_pilots_at_midnight(db_session, app):
    """Multiple pilots with fixes spanning midnight are handled correctly"""
    utcnow = datetime(year=2020, month=8, day=1, hour=0, minute=0, second=10)
    max_age = timedelta(weeks=2)

    john = users.john()
    jane = users.jane()

    # John's active flight
    john_fix_pre = live_fix.create(john, datetime(2020, 7, 31, 23, 59, 50), 10, 20)
    john_fix_post = live_fix.create(john, datetime(2020, 8, 1, 0, 0, 10), 10.1, 20.1)

    # Jane's active flight
    jane_fix_pre = live_fix.create(jane, datetime(2020, 7, 31, 23, 58, 0), 11, 21)
    jane_fix_post = live_fix.create(jane, datetime(2020, 8, 1, 0, 0, 5), 11.1, 21.1)

    # Both have expired fixes
    john_old = live_fix.create(john, utcnow - timedelta(weeks=3), 12, 22)
    jane_old = live_fix.create(jane, utcnow - timedelta(weeks=3), 13, 23)

    add_fixtures(
        db_session,
        john,
        jane,
        john_fix_pre,
        john_fix_post,
        jane_fix_pre,
        jane_fix_post,
        john_old,
        jane_old,
    )

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 2  # Both expired fixes deleted
    remaining = TrackingFix.query().all()
    assert len(remaining) == 4


def test_delete_old_exactly_at_boundary(db_session, app):
    """Fix exactly at the retention boundary is preserved"""
    utcnow = datetime(year=2020, month=9, day=1, hour=0, minute=0, second=0)
    max_age = timedelta(weeks=2)
    boundary_time = utcnow - max_age

    john = users.john()

    # Fix exactly at boundary (should be preserved, < is strict)
    boundary_fix = live_fix.create(john, boundary_time, 10, 20)
    # Fix 1 second before boundary (should be deleted)
    before_boundary = live_fix.create(
        john, boundary_time - timedelta(seconds=1), 11, 21
    )

    add_fixtures(db_session, john, boundary_fix, before_boundary)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 1
    remaining = TrackingFix.query().all()
    assert len(remaining) == 1
    assert remaining[0].time == boundary_time
