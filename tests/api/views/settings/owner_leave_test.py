# -*- coding: utf-8 -*-
import pytest

from skylines.model import Club, User
from tests.api import auth_for


@pytest.mark.parametrize("action", ["leave", "switch"])
@pytest.mark.parametrize(
    "role,allowed",
    [("owner", False), ("member", True), ("admin", True), ("unrelated", True)],
)
def test_owner_must_hand_over_before_leaving_or_switching(
    client, club_roles, role, allowed, action
):
    club, actor, owner, member, other = club_roles(role)
    club_id = None if action == "leave" else other.id

    res = client.post(
        "/settings",
        headers=auth_for(actor),
        json={"clubId": club_id, "firstName": "Changed"},
    )

    assert res.status_code == (200 if allowed else 422)
    stored = User.get(actor.id)
    if allowed:
        assert stored.club_id == club_id
        assert stored.first_name == u"Changed"
    else:
        assert res.json == {"error": "owner-must-transfer"}
        assert stored.club_id == club.id
        assert stored.first_name == u"Jane"


@pytest.mark.parametrize(
    "role,allowed",
    [("owner", False), ("member", True), ("admin", True), ("unrelated", True)],
)
def test_owner_must_hand_over_before_creating_another_club(
    client, club_roles, role, allowed
):
    club, actor, owner, member, other = club_roles(role)

    res = client.put("/clubs", headers=auth_for(actor), json={"name": "A New Club"})

    assert res.status_code == (200 if allowed else 422)
    if allowed:
        new_club = Club.get(res.json["id"])
        assert new_club.owner_id == actor.id
        assert User.get(actor.id).club_id == new_club.id
    else:
        assert res.json == {"error": "owner-must-transfer"}
        assert Club.query(name=u"A New Club").count() == 0
        assert User.get(actor.id).club_id == club.id


@pytest.mark.parametrize("action", ["leave", "switch"])
def test_former_owner_can_leave_after_handover(client, club_roles, action):
    club, actor, owner, member, other = club_roles("owner")
    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"ownerId": member.id},
    )
    assert res.status_code == 200

    club_id = None if action == "leave" else other.id
    res = client.post("/settings", headers=auth_for(actor), json={"clubId": club_id})

    assert res.status_code == 200
    assert User.get(actor.id).club_id == club_id


def test_stored_owner_who_left_can_switch(db_session, client, club_roles):
    club, actor, owner, member, other = club_roles("owner")
    actor.club_id = None
    db_session.commit()

    res = client.post("/settings", headers=auth_for(actor), json={"clubId": other.id})

    assert res.status_code == 200
    assert User.get(actor.id).club_id == other.id
    assert Club.get(club.id).owner_id == actor.id
