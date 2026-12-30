# -*- coding: utf-8 -*-
import pytest

from skylines.model import Club, User
from tests.api import auth_for
from tests.data import clubs, users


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
    return club, other, actor, member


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
def test_assign_owner(db_session, client, role, allowed):
    club, other, actor, member = _setup(db_session, role)
    headers = {} if role == "signed_out" else auth_for(actor)

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=headers,
        json={"ownerId": member.id},
    )
    club = Club.get(club.id)
    if allowed:
        assert res.status_code == 200
        assert club.owner_id == member.id
    else:
        assert res.status_code == (401 if role == "signed_out" else 403)
        assert club.owner_id != member.id


@pytest.mark.parametrize(
    "kind",
    ["not_member", "other_club", "missing"],
)
def test_assign_owner_rejects_non_members(db_session, client, kind):
    club, other, actor, member = _setup(db_session, "owner")
    outsider = users.jane(email_address=u"outsider@doe.com")
    db_session.add(outsider)
    db_session.flush()
    if kind == "other_club":
        outsider.club_id = other.id
    db_session.commit()

    owner_id = 999999999 if kind == "missing" else outsider.id
    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"name": "Changed", "ownerId": owner_id},
    )
    assert res.status_code == 422
    assert res.json == {"error": "owner-must-be-member"}
    club = Club.get(club.id)
    assert club.owner_id == actor.id
    assert club.name == u"Sportflug Niederberg"


def test_assign_owner_null_is_rejected(db_session, client):
    club, other, actor, member = _setup(db_session, "owner")
    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"ownerId": None},
    )
    assert res.status_code == 422
    assert Club.get(club.id).owner_id == actor.id


def test_handover_removes_old_owner_rights(db_session, client):
    club, other, actor, member = _setup(db_session, "owner")
    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"ownerId": member.id},
    )
    assert res.status_code == 200

    res = client.get("/clubs/{id}".format(id=club.id), headers=auth_for(actor))
    assert res.json["isWritable"] is False
    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"name": "Nope"},
    )
    assert res.status_code == 403
    assert Club.get(club.id).name == u"Sportflug Niederberg"

    res = client.get("/clubs/{id}".format(id=club.id), headers=auth_for(member))
    assert res.json["isWritable"] is True


def test_create_ignores_owner_id(db_session, client, test_user):
    other = users.john()
    db_session.add(other)
    db_session.commit()

    res = client.put(
        "/clubs",
        headers=auth_for(test_user),
        json={"name": "LV Aachen", "ownerId": other.id},
    )
    assert res.status_code == 200
    assert Club.get(res.json["id"]).owner_id == test_user.id


@pytest.mark.parametrize("stored_owner", ["none", "left"])
def test_admin_can_edit_without_current_owner(db_session, client, stored_owner):
    club, member, admin = clubs.sfn(), users.max(), users.jane(admin=True)
    if stored_owner == "none":
        db_session.add_all([club, member, admin])
        db_session.flush()
        member.club_id = club.id
        db_session.commit()
    else:
        owner = users.john()
        clubs.commit_owner_member(db_session, club, owner, member)
        owner.club_id = None
        member.club_id = club.id
        db_session.add(admin)
        db_session.commit()

    owner_id = club.owner_id
    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(admin),
        json={"name": "foobar", "website": "https://foobar.de"},
    )
    assert res.status_code == 200
    club = Club.get(club.id)
    assert (club.name, club.website, club.owner_id) == (
        u"foobar",
        u"https://foobar.de",
        owner_id,
    )

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(admin),
        json={"ownerId": member.id},
    )
    assert res.status_code == 200
    assert Club.get(club.id).owner_id == member.id


def test_admin_can_edit_club_with_no_members(db_session, client):
    club, admin = clubs.sfn(), users.jane(admin=True)
    db_session.add_all([club, admin])
    db_session.commit()

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(admin),
        json={"name": "Empty Club"},
    )
    assert res.status_code == 200
    club = Club.get(club.id)
    assert club.name == u"Empty Club"
    assert club.owner_id is None
    assert User.query().filter_by(club_id=club.id).count() == 0
