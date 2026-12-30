# -*- coding: utf-8 -*-
import pytest

from skylines.model import Club
from tests.api import auth_for
from tests.data import clubs, users


@pytest.mark.parametrize(
    "owns,member_of,admin,writable",
    [
        (True, "club", False, True),
        (False, "club", False, False),
        (True, None, False, False),
        (True, "other", False, False),
        (False, None, True, True),
        (False, None, False, False),
        (None, "club", False, False),
    ],
    ids=[
        "owner_member",
        "member",
        "owner_left",
        "owner_switched",
        "admin",
        "unrelated",
        "no_owner_member",
    ],
)
def test_is_writable_get_and_post(db_session, client, owns, member_of, admin, writable):
    club, other, user = clubs.sfn(), clubs.lva(), users.jane(admin=admin)

    if owns is True:
        clubs.commit_owner_member(db_session, club, user)
    elif owns is False:
        clubs.commit_owner_member(db_session, club, users.john(), user)
    else:
        db_session.add_all([club, user])
        db_session.flush()

    if member_of == "other":
        db_session.add(other)
        db_session.flush()
        user.club_id = other.id
    else:
        user.club_id = club.id if member_of == "club" else None
    db_session.commit()

    headers = auth_for(user)
    res = client.get("/clubs/{id}".format(id=club.id), headers=headers)
    assert res.status_code == 200
    assert res.json["isWritable"] is writable

    res = client.post(
        "/clubs/{id}".format(id=club.id),
        headers=headers,
        json={"name": "foobar", "website": "https://foobar.de"},
    )
    club = Club.get(club.id)
    if writable:
        assert res.status_code == 200
        assert (club.name, club.website) == (u"foobar", u"https://foobar.de")
    else:
        assert res.status_code == 403
        assert res.json == {"error": "forbidden"}
        assert (club.name, club.website) == (u"Sportflug Niederberg", None)
