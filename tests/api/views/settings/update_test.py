# -*- coding: utf-8 -*-
from skylines.model import User
from tests.api import auth_for
from tests.data import add_fixtures, users


def test_update_profile_and_units(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={
            u"firstName": u"J\u00f6rg",
            u"lastName": u"M\u00fcller",
            u"email": u"joerg@example.com",
            u"trackingCallsign": u"JM1",
            u"trackingDelay": 15,
            u"distanceUnit": 2,
            u"speedUnit": 0,
            u"liftUnit": 1,
            u"altitudeUnit": 1,
        },
    )
    assert res.status_code == 200
    assert res.json == {}

    stored = User.get(john.id)
    assert stored.first_name == u"J\u00f6rg"
    assert stored.last_name == u"M\u00fcller"
    assert stored.email_address == u"joerg@example.com"
    assert stored.tracking_callsign == u"JM1"
    assert stored.tracking_delay == 15
    assert stored.distance_unit == 2
    assert stored.speed_unit == 0
    assert stored.lift_unit == 1
    assert stored.altitude_unit == 1


def test_email_exists_already(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={u"email": jane.email_address},
    )
    assert res.status_code == 422
    assert res.json == {u"error": u"email-exists-already"}

    assert User.get(john.id).email_address == john.email_address


def test_validation_failed(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={u"firstName": u"", u"email": u"not-an-email"},
    )
    assert res.status_code == 422
    assert res.json[u"error"] == u"validation-failed"
    assert u"firstName" in res.json[u"fields"]
    assert u"email" in res.json[u"fields"]


def test_invalid_request(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post("/settings", headers=auth_for(john), data="foobar?")
    assert res.status_code == 400
    assert res.json == {u"error": u"invalid-request"}


def test_unauthenticated(client):
    res = client.post("/settings", json={u"firstName": u"Nope"})
    assert res.status_code == 401
