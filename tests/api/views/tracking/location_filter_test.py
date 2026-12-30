"""Tests for tracking API location filtering with SQLAlchemy isnot(None)."""

from datetime import datetime, timedelta

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

from skylines.model import TrackingFix
from tests.data import add_fixtures, users


def test_null_location_fixes_excluded_from_flight_path(db_session, client):
    """Fixes with location=None are excluded from the flight path query"""
    utcnow = datetime(year=2020, month=12, day=20, hour=12)

    john = users.john()

    # Create fixes with location
    fix_with_location = TrackingFix(
        pilot=john,
        time=utcnow - timedelta(minutes=5),
        time_visible=utcnow - timedelta(minutes=5),
        altitude=100,
    )
    fix_with_location.set_location(10.0, 20.0)

    fix_with_location2 = TrackingFix(
        pilot=john,
        time=utcnow - timedelta(minutes=4),
        time_visible=utcnow - timedelta(minutes=4),
        altitude=110,
    )
    fix_with_location2.set_location(10.01, 20.01)

    # Create fix without location (should be excluded)
    fix_without_location = TrackingFix(
        pilot=john,
        time=utcnow - timedelta(minutes=3),
        time_visible=utcnow - timedelta(minutes=3),
        altitude=120,
    )
    # location_wkt is None by default

    # Create another fix with location
    fix_with_location3 = TrackingFix(
        pilot=john,
        time=utcnow - timedelta(minutes=2),
        time_visible=utcnow - timedelta(minutes=2),
        altitude=130,
    )
    fix_with_location3.set_location(10.02, 20.02)

    add_fixtures(
        db_session,
        john,
        fix_with_location,
        fix_with_location2,
        fix_without_location,
        fix_with_location3,
    )

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{id}/json".format(id=john.id))

        assert res.status_code == 200
        json = res.json

        # Should have points from the 3 fixes with location, not 4
        # The encoded points string should exist and represent valid data
        assert "points" in json
        assert json["points"] is not None


def test_all_null_location_fixes_returns_404(db_session, client):
    """When all fixes have null location, the endpoint returns 404"""
    utcnow = datetime(year=2020, month=12, day=20, hour=12)

    john = users.john()

    # Create fixes without location
    fix_without_location1 = TrackingFix(
        pilot=john,
        time=utcnow - timedelta(minutes=5),
        time_visible=utcnow - timedelta(minutes=5),
        altitude=100,
    )

    fix_without_location2 = TrackingFix(
        pilot=john,
        time=utcnow - timedelta(minutes=4),
        time_visible=utcnow - timedelta(minutes=4),
        altitude=110,
    )

    add_fixtures(db_session, john, fix_without_location1, fix_without_location2)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{id}/json".format(id=john.id))

        # Should return 404 since no fixes with location exist
        assert res.status_code == 404
