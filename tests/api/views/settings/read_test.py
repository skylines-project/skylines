# -*- coding: utf-8 -*-
from tests.api import auth_for
from tests.data import add_fixtures, clubs, users


def test_read_settings(db_session, client):
    john = users.john(club=clubs.lva())
    john.tracking_callsign = "JD"
    john.tracking_delay = 5
    john.distance_unit = 2
    john.speed_unit = 0
    john.lift_unit = 1
    john.altitude_unit = 1
    add_fixtures(db_session, john)

    res = client.get("/settings", headers=auth_for(john))
    assert res.status_code == 200

    expected = {
        "email": "johnny@doe.com",
        "firstName": "John",
        "lastName": "Doe",
        "name": "John Doe",
        "club": {"id": john.club.id, "name": "LV Aachen"},
        "trackingCallsign": "JD",
        "trackingDelay": 5,
        "trackingKey": john.tracking_key_hex,
        "distanceUnit": 2,
        "speedUnit": 0,
        "liftUnit": 1,
        "altitudeUnit": 1,
        "followers": 0,
        "following": 0,
    }
    for key, value in expected.items():
        assert res.json[key] == value


def test_unauthenticated(client):
    res = client.get("/settings")
    assert res.status_code == 401
