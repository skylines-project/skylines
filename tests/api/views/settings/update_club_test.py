# -*- coding: utf-8 -*-
from skylines.model import Event, Flight, User
from tests.api import auth_for
from tests.data import add_fixtures, clubs, flights, igcs, users


def test_unknown_club(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={u"clubId": 999999999},
    )
    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-club"}
    assert User.get(john.id).club_id is None


def test_join_club_updates_clubless_flights(db_session, client):
    lva = clubs.lva()
    sfn = clubs.sfn()
    john = users.john()
    clubless = flights.one(igc_file=igcs.simple(owner=john, md5=u"a" * 32))
    clubbed = flights.one(igc_file=igcs.simple(owner=john, md5=u"b" * 32), club=sfn)
    add_fixtures(db_session, lva, sfn, john, clubless, clubbed)

    assert clubless.club_id is None
    assert clubbed.club_id == sfn.id

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={u"clubId": lva.id},
    )
    assert res.status_code == 200
    assert res.json == {}

    stored = User.get(john.id)
    assert stored.club_id == lva.id

    assert Flight.get(clubless.id).club_id == lva.id
    assert Flight.get(clubbed.id).club_id == sfn.id

    events = Event.query(type=Event.Type.CLUB_JOIN, actor_id=john.id).all()
    assert len(events) == 1
    assert events[0].club_id == lva.id


def test_leave_club(db_session, client):
    lva = clubs.lva()
    john = users.john(club=lva)
    add_fixtures(db_session, john)

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={u"clubId": None},
    )
    assert res.status_code == 200
    assert res.json == {}

    assert User.get(john.id).club_id is None
    assert Event.query(type=Event.Type.CLUB_JOIN, actor_id=john.id).count() == 0
