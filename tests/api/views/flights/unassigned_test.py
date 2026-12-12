"""Tests for /flights/unassigned endpoint with SQLAlchemy is_(None) fix."""

from tests.api import auth_for
from tests.data import add_fixtures, igcs, flights, users


def test_unassigned_returns_flights_without_pilot(db_session, client):
    """Flights with pilot_id=None owned by the user are returned"""
    john = users.john()

    # Flight without pilot (unassigned), owned by john
    unassigned_flight = flights.one(
        igc_file=igcs.simple(owner=john),
        pilot=None,
    )

    add_fixtures(db_session, unassigned_flight)

    res = client.get("/flights/unassigned", headers=auth_for(john))

    assert res.status_code == 200
    assert res.json["count"] == 1
    assert len(res.json["flights"]) == 1
    assert res.json["flights"][0]["id"] == unassigned_flight.id


def test_unassigned_excludes_flights_with_pilot(db_session, client):
    """Flights with pilot_id set are excluded from unassigned list"""
    john = users.john()
    jane = users.jane()

    # Flight with pilot assigned (should be excluded)
    assigned_flight = flights.one(
        igc_file=igcs.simple(owner=john),
        pilot=jane,
    )

    # Flight without pilot (should be included)
    unassigned_flight = flights.one(
        igc_file=igcs.simple(owner=john, md5="different_md5"),
        pilot=None,
    )

    add_fixtures(db_session, assigned_flight, unassigned_flight)

    res = client.get("/flights/unassigned", headers=auth_for(john))

    assert res.status_code == 200
    assert res.json["count"] == 1
    assert len(res.json["flights"]) == 1
    assert res.json["flights"][0]["id"] == unassigned_flight.id


def test_unassigned_only_returns_own_flights(db_session, client):
    """Only flights owned by the authenticated user are returned"""
    john = users.john()
    jane = users.jane()

    # Flight without pilot, owned by john
    john_unassigned = flights.one(
        igc_file=igcs.simple(owner=john),
        pilot=None,
    )

    # Flight without pilot, owned by jane (should not appear for john)
    jane_unassigned = flights.one(
        igc_file=igcs.simple(owner=jane, md5="jane_md5"),
        pilot=None,
    )

    add_fixtures(db_session, john_unassigned, jane_unassigned)

    res = client.get("/flights/unassigned", headers=auth_for(john))

    assert res.status_code == 200
    assert res.json["count"] == 1
    assert len(res.json["flights"]) == 1
    assert res.json["flights"][0]["id"] == john_unassigned.id


def test_unassigned_requires_authentication(db_session, client):
    """The unassigned endpoint requires authentication"""
    res = client.get("/flights/unassigned")

    assert res.status_code == 401
