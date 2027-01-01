from datetime import datetime

from tests.api import auth_for
from tests.data import add_fixtures, igcs, flights, users, flight_comments

from skylines.model import Follower, TrackingSession


def test_export_without_authentication(client):
    res = client.get("/account/export")
    assert res.status_code == 401


def test_export_empty_account(client, test_user):
    res = client.get("/account/export", headers=auth_for(test_user))
    assert res.status_code == 200

    assert res.json["user"]["id"] == test_user.id
    assert res.json["user"]["email"] == test_user.email_address
    assert res.json["user"]["firstName"] == test_user.first_name
    assert res.json["user"]["lastName"] == test_user.last_name
    assert res.json["flights"] == []
    assert res.json["comments"] == []
    assert res.json["trackingSessions"] == []
    assert res.json["followers"] == []
    assert res.json["following"] == []


def test_export_includes_user_data(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    comment = flight_comments.yeah(flight=flight, user=john)
    session = TrackingSession(
        pilot=john,
        time_created=datetime(2021, 5, 1, 12, 0, 0),
        client="XCSoar",
        client_version="7.0",
    )
    follower = Follower(source=jane, destination=john)
    following = Follower(source=john, destination=jane)
    add_fixtures(db_session, john, jane, flight, comment, session, follower, following)

    res = client.get("/account/export", headers=auth_for(john))
    assert res.status_code == 200

    assert res.json["user"]["id"] == john.id
    assert res.json["user"]["email"] == "johnny@doe.com"
    assert res.json["user"]["name"] == "John Doe"

    assert len(res.json["flights"]) == 1
    assert res.json["flights"][0]["id"] == flight.id

    assert len(res.json["comments"]) == 1
    assert res.json["comments"][0]["flightId"] == flight.id
    assert res.json["comments"][0]["text"] == "Yeah!"

    assert len(res.json["trackingSessions"]) == 1
    assert res.json["trackingSessions"][0]["client"] == "XCSoar"

    assert res.json["followers"] == [{"id": jane.id, "name": "Jane Doe"}]
    assert res.json["following"] == [{"id": jane.id, "name": "Jane Doe"}]


def test_export_only_own_data(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = flights.one(igc_file=igcs.simple(owner=jane))
    comment = flight_comments.yeah(flight=flight, user=jane)
    session = TrackingSession(pilot=jane)
    add_fixtures(db_session, john, jane, flight, comment, session)

    res = client.get("/account/export", headers=auth_for(john))
    assert res.status_code == 200

    assert res.json["user"]["id"] == john.id
    assert res.json["flights"] == []
    assert res.json["comments"] == []
    assert res.json["trackingSessions"] == []
