# -*- coding: utf-8 -*-
import pytest

from skylines.model import Club, User
from tests.api import auth_for
from tests.data import clubs, users


def _owner_member(db_session):
    owner = users.john()
    club = clubs.commit_owner_member(db_session, clubs.sfn(), owner)
    return club, owner


@pytest.mark.parametrize("club_id", ["none", "other"])
def test_owner_cannot_leave_or_switch(db_session, client, club_id):
    club, owner = _owner_member(db_session)
    other = clubs.lva()
    db_session.add(other)
    db_session.commit()

    res = client.post(
        "/settings",
        headers=auth_for(owner),
        json={
            "firstName": "Changed",
            "clubId": None if club_id == "none" else other.id,
        },
    )
    assert res.status_code == 422
    assert res.json == {"error": "owner-must-transfer"}
    stored = User.get(owner.id)
    assert stored.club_id == club.id
    assert stored.first_name == u"John"


def test_owner_cannot_create_another_club(db_session, client):
    club, owner = _owner_member(db_session)
    res = client.put("/clubs", headers=auth_for(owner), json={"name": "LV Aachen"})
    assert res.status_code == 422
    assert res.json == {"error": "owner-must-transfer"}
    assert User.get(owner.id).club_id == club.id
    assert Club.query().filter_by(name=u"LV Aachen").count() == 0
    assert Club.get(club.id).owner_id == owner.id


@pytest.mark.parametrize("action", ["leave", "switch", "create"])
def test_former_member_owner_is_not_blocked(db_session, client, action):
    club, owner = _owner_member(db_session)
    owner.club_id = None
    other = clubs.lva()
    db_session.add(other)
    db_session.commit()

    if action == "create":
        res = client.put("/clubs", headers=auth_for(owner), json={"name": "New Club"})
        assert res.status_code == 200
        assert User.get(owner.id).club_id == res.json["id"]
    else:
        res = client.post(
            "/settings",
            headers=auth_for(owner),
            json={"clubId": None if action == "leave" else other.id},
        )
        assert res.status_code == 200
        expected = None if action == "leave" else other.id
        assert User.get(owner.id).club_id == expected

    assert Club.get(club.id).owner_id == owner.id
