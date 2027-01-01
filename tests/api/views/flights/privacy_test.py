from tests.api import auth_for
from tests.data import add_fixtures, igcs, flights, users

from skylines.model import Flight


def test_make_flight_private_and_public_again(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john, jane)

    # flight is public by default: jane can view it
    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert res.json["flight"]["privacyLevel"] == Flight.PrivacyLevel.PUBLIC

    # flight shows up in john's public flight list
    res = client.get("/flights/pilot/{id}".format(id=john.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert res.json["count"] == 1

    # john makes the flight private
    res = client.post(
        "/flights/{id}".format(id=flight.id),
        headers=auth_for(john),
        json={"privacyLevel": Flight.PrivacyLevel.PRIVATE},
    )
    assert res.status_code == 200
    assert res.json == {}

    # jane can no longer view the flight
    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 404

    # flight is gone from john's public flight list for jane
    res = client.get("/flights/pilot/{id}".format(id=john.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert res.json["count"] == 0

    # john can still view his own flight
    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json["flight"]["privacyLevel"] == Flight.PrivacyLevel.PRIVATE

    # john publishes the flight again
    res = client.post(
        "/flights/{id}".format(id=flight.id),
        headers=auth_for(john),
        json={"privacyLevel": Flight.PrivacyLevel.PUBLIC},
    )
    assert res.status_code == 200

    # jane can view the flight again
    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert res.json["flight"]["privacyLevel"] == Flight.PrivacyLevel.PUBLIC

    res = client.get("/flights/pilot/{id}".format(id=john.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert res.json["count"] == 1


def test_privacy_change_requires_write_access(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john, jane)

    res = client.post(
        "/flights/{id}".format(id=flight.id),
        headers=auth_for(jane),
        json={"privacyLevel": Flight.PrivacyLevel.PRIVATE},
    )
    assert res.status_code == 403

    assert Flight.get(flight.id).privacy_level == Flight.PrivacyLevel.PUBLIC


def test_privacy_change_unauthenticated(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john)

    res = client.post(
        "/flights/{id}".format(id=flight.id),
        json={"privacyLevel": Flight.PrivacyLevel.PRIVATE},
    )
    assert res.status_code == 401


def test_privacy_level_out_of_range(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john)

    res = client.post(
        "/flights/{id}".format(id=flight.id),
        headers=auth_for(john),
        json={"privacyLevel": 42},
    )
    assert res.status_code == 422

    assert Flight.get(flight.id).privacy_level == Flight.PrivacyLevel.PUBLIC
