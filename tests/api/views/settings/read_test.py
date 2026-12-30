# -*- coding: utf-8 -*-
from tests.api import auth_for
from tests.data import add_fixtures, clubs, users


def test_read_settings(db_session, client):
    john = users.john(club=clubs.lva())
    john.tracking_callsign = u"JD"
    john.tracking_delay = 5
    john.distance_unit = 2
    john.speed_unit = 0
    john.lift_unit = 1
    john.altitude_unit = 1
    add_fixtures(db_session, john)

    res = client.get("/settings", headers=auth_for(john))
    assert res.status_code == 200

    expected = {
        u"email": u"johnny@doe.com",
        u"firstName": u"John",
        u"lastName": u"Doe",
        u"name": u"John Doe",
        u"club": {u"id": john.club.id, u"name": u"LV Aachen"},
        u"trackingCallsign": u"JD",
        u"trackingDelay": 5,
        u"trackingKey": john.tracking_key_hex,
        u"distanceUnit": 2,
        u"speedUnit": 0,
        u"liftUnit": 1,
        u"altitudeUnit": 1,
        u"followers": 0,
        u"following": 0,
    }
    for key, value in expected.items():
        assert res.json[key] == value


def test_unauthenticated(client):
    res = client.get("/settings")
    assert res.status_code == 401
