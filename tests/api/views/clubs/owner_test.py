# -*- coding: utf-8 -*-
import pytest

from skylines.model import Club
from tests.api import auth_for
from tests.data import users


@pytest.mark.parametrize(
    "role,allowed",
    [("owner", True), ("member", False), ("admin", True), ("unrelated", False)],
)
def test_assign_owner(client, club_roles, role, allowed):
    club, actor, owner, member, other = club_roles(role)

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"ownerId": member.id},
    )

    assert res.status_code == (200 if allowed else 403)
    assert Club.get(club.id).owner_id == (member.id if allowed else owner.id)


@pytest.mark.parametrize("kind", ["clubless", "other_club", "missing"])
def test_assign_owner_rejects_non_members(db_session, client, club_roles, kind):
    club, actor, owner, member, other = club_roles("owner")
    outsider = users.max(email_address=u"outsider@doe.com")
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
    stored = Club.get(club.id)
    assert stored.owner_id == owner.id
    assert stored.name == u"Sportflug Niederberg"


def test_assign_owner_rejects_null(client, club_roles):
    club, actor, owner, member, other = club_roles("owner")

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"ownerId": None},
    )

    assert res.status_code == 422
    assert res.json["error"] == "validation-failed"
    assert Club.get(club.id).owner_id == owner.id


def test_handover_moves_edit_rights(client, club_roles):
    club, actor, owner, member, other = club_roles("owner")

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
        json={"name": "Not allowed"},
    )
    assert res.status_code == 403

    res = client.get("/clubs/{id}".format(id=club.id), headers=auth_for(member))
    assert res.json["isWritable"] is True


@pytest.mark.parametrize("stored_owner", ["missing", "left"])
def test_admin_can_edit_and_replace_missing_current_owner(
    db_session, client, club_roles, stored_owner
):
    club, actor, owner, member, other = club_roles("admin")
    if stored_owner == "missing":
        club.owner_id = None
    else:
        owner.club_id = None
    db_session.commit()
    stored_owner_id = club.owner_id

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"name": "Changed", "website": "https://foobar.de"},
    )

    assert res.status_code == 200
    stored = Club.get(club.id)
    assert (stored.name, stored.website, stored.owner_id) == (
        u"Changed",
        u"https://foobar.de",
        stored_owner_id,
    )

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=auth_for(actor),
        json={"ownerId": member.id},
    )

    assert res.status_code == 200
    assert Club.get(club.id).owner_id == member.id
