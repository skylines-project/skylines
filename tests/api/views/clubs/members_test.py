# -*- coding: utf-8 -*-
import pytest

from skylines.model import Flight, User
from tests.api import auth_for
from tests.data import clubs, flights, igcs, users


def _setup(db_session, role):
    club, other, owner, actor = clubs.sfn(), clubs.lva(), users.john(), users.jane()
    member = users.max()

    if role == "owner":
        clubs.commit_owner_member(db_session, club, actor, member)
    elif role == "owner_left":
        clubs.commit_owner_member(db_session, club, actor, member)
        actor.club_id = None
        db_session.commit()
    elif role == "admin":
        actor.admin = True
        clubs.commit_owner_member(db_session, club, owner, actor, member)
    elif role == "member":
        clubs.commit_owner_member(db_session, club, owner, actor, member)
    else:
        clubs.commit_owner_member(db_session, club, owner, member)
        db_session.add(actor)
        db_session.commit()

    member.club_id = club.id
    if role in ("admin", "member"):
        actor.club_id = club.id
    db_session.add(other)
    db_session.commit()
    return club, other, actor, member, owner if role != "owner" else actor


@pytest.mark.parametrize(
    "role,allowed",
    [
        ("owner", True),
        ("member", False),
        ("owner_left", False),
        ("admin", True),
        ("unrelated", False),
        ("signed_out", False),
    ],
)
def test_remove_member(db_session, client, role, allowed):
    club, other, actor, member, owner = _setup(db_session, role)
    flight = flights.one(igc_file=igcs.simple(owner=member), club=club)
    db_session.add(flight)
    db_session.commit()
    headers = {} if role == "signed_out" else auth_for(actor)

    res = client.delete(
        "/clubs/{club}/members/{user}".format(club=club.id, user=member.id),
        headers=headers,
    )
    stored = User.get(member.id)
    if allowed:
        assert res.status_code == 200
        assert stored is not None
        assert stored.club_id is None
        assert Flight.get(flight.id).club_id == club.id
    else:
        assert res.status_code == (401 if role == "signed_out" else 403)
        assert stored.club_id == club.id
        assert Flight.get(flight.id).club_id == club.id


def test_remove_missing_member_is_404(db_session, client):
    club, other, actor, member, owner = _setup(db_session, "owner")
    outsider = users.jane(email_address=u"outsider@doe.com")
    db_session.add(outsider)
    db_session.commit()

    res = client.delete(
        "/clubs/{club}/members/{user}".format(club=club.id, user=outsider.id),
        headers=auth_for(actor),
    )
    assert res.status_code == 404
    assert User.get(outsider.id).club_id is None

    res = client.delete(
        "/clubs/{club}/members/999999999".format(club=club.id),
        headers=auth_for(actor),
    )
    assert res.status_code == 404


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_cannot_remove_owner(db_session, client, role):
    club, other, actor, member, owner = _setup(db_session, role)
    res = client.delete(
        "/clubs/{club}/members/{user}".format(club=club.id, user=owner.id),
        headers=auth_for(actor),
    )
    assert res.status_code == 422
    assert res.json == {"error": "owner-must-transfer"}
    assert User.get(owner.id).club_id == club.id
