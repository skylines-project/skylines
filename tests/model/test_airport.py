"""Tests for Airport model date handling across UTC midnight."""

from datetime import datetime, timedelta

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from skylines.model import Airport
from skylines.model.geo import Location
from tests.data import add_fixtures


def test_by_location_evaluates_date_at_call_time(db_session):
    """by_location computes current UTC time on each call, not at import"""
    airport = Airport(
        name="Test Airport",
        country_code="DE",
        location_wkt=from_shape(Point(10.0, 50.0), srid=4326),
    )
    add_fixtures(db_session, airport)

    location = Location(latitude=50.0, longitude=10.0)

    # First call at 23:59 UTC
    time1 = datetime(2020, 12, 31, 23, 59, 0)
    with patch("skylines.model.airport.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = time1
        result1 = Airport.by_location(location, distance_threshold=None)
        assert result1 is not None

    # Second call at 00:01 UTC (next day)
    time2 = datetime(2021, 1, 1, 0, 1, 0)
    with patch("skylines.model.airport.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = time2
        result2 = Airport.by_location(location, distance_threshold=None)
        assert result2 is not None


def test_by_location_respects_valid_until_across_midnight(db_session):
    """by_location correctly filters by valid_until across UTC midnight"""
    midnight = datetime(2021, 1, 1, 0, 0, 0)

    # Airport valid until just before midnight
    expired_airport = Airport(
        name="Expired Airport",
        country_code="DE",
        location_wkt=from_shape(Point(10.0, 50.0), srid=4326),
        valid_until=midnight - timedelta(minutes=1),
    )
    # Airport still valid after midnight
    valid_airport = Airport(
        name="Valid Airport",
        country_code="DE",
        location_wkt=from_shape(Point(10.001, 50.001), srid=4326),
        valid_until=midnight + timedelta(days=1),
    )
    add_fixtures(db_session, expired_airport, valid_airport)

    location = Location(latitude=50.0, longitude=10.0)

    # At midnight, only valid_airport should be returned
    with patch("skylines.model.airport.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = midnight
        result = Airport.by_location(location, distance_threshold=None)
        assert result is not None
        assert result.name == "Valid Airport"


def test_by_bbox_evaluates_date_at_call_time(db_session):
    """by_bbox computes current UTC time on each call, not at import"""
    from skylines.model.geo import Bounds, Location

    airport = Airport(
        name="Test Airport",
        country_code="DE",
        location_wkt=from_shape(Point(10.0, 50.0), srid=4326),
    )
    add_fixtures(db_session, airport)

    bbox = Bounds(Location(49.0, 9.0), Location(51.0, 11.0))

    # First call at 23:59 UTC
    time1 = datetime(2020, 12, 31, 23, 59, 0)
    with patch("skylines.model.airport.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = time1
        result1 = list(Airport.by_bbox(bbox))
        assert len(result1) == 1

    # Second call at 00:01 UTC (next day)
    time2 = datetime(2021, 1, 1, 0, 1, 0)
    with patch("skylines.model.airport.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = time2
        result2 = list(Airport.by_bbox(bbox))
        assert len(result2) == 1


def test_by_bbox_respects_valid_until_across_midnight(db_session):
    """by_bbox correctly filters by valid_until across UTC midnight"""
    from skylines.model.geo import Bounds, Location

    midnight = datetime(2021, 1, 1, 0, 0, 0)

    expired_airport = Airport(
        name="Expired Airport",
        country_code="DE",
        location_wkt=from_shape(Point(10.0, 50.0), srid=4326),
        valid_until=midnight - timedelta(minutes=1),
    )
    valid_airport = Airport(
        name="Valid Airport",
        country_code="DE",
        location_wkt=from_shape(Point(10.001, 50.001), srid=4326),
        valid_until=midnight + timedelta(days=1),
    )
    add_fixtures(db_session, expired_airport, valid_airport)

    bbox = Bounds(Location(49.0, 9.0), Location(51.0, 11.0))

    # At midnight, only valid_airport should be returned
    with patch("skylines.model.airport.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = midnight
        results = list(Airport.by_bbox(bbox))
        assert len(results) == 1
        assert results[0].name == "Valid Airport"
