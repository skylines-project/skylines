# -*- coding: utf-8 -*-
import pytest

from skylines.model import Flight, User
from tests.api import auth_for
from tests.data import flights, igcs, users


@pytest.mark.parametrize(
    "role,allowed",
    [("owner", True), ("member", False), ("admin", True), ("unrelated", False)],
)
def test_remove_member(db_session, client, club_roles, role, allowed):
    club, actor, owner, member, other = club_roles(role)
    flight = flights.one(igc_file=igcs.simple(owner=member), club=club)
    db_session.add(flight)
    db_session.commit()

    res = client.delete(
        "/clubs/{club}/members/{user}".format(club=club.id, user=member.id),
        headers=auth_for(actor),
    )

    assert res.status_code == (200 if allowed else 403)
    stored = User.get(member.id)
    assert stored is not None
    assert stored.club_id == (None if allowed else club.id)
    assert Flight.get(flight.id).club_id == club.id


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_cannot_remove_current_owner(client, club_roles, role):
    club, actor, owner, member, other = club_roles(role)

    res = client.delete(
        "/clubs/{club}/members/{user}".format(club=club.id, user=owner.id),
        headers=auth_for(actor),
    )

    assert res.status_code == 422
    assert res.json == {"error": "owner-must-transfer"}
    assert User.get(owner.id).club_id == club.id


def test_remove_non_member_is_404(db_session, client, club_roles):
    club, actor, owner, member, other = club_roles("owner")
    outsider = users.jane(email_address=u"outsider@doe.com")
    db_session.add(outsider)
    db_session.commit()

    res = client.delete(
        "/clubs/{club}/members/{user}".format(club=club.id, user=outsider.id),
        headers=auth_for(actor),
    )
    assert res.status_code == 404
    assert res.json == {
        "message": "The requested URL was not found on the server. "
        "If you entered the URL manually please check your spelling and try again."
    }
    assert User.get(outsider.id).club_id is None

    res = client.delete(
        "/clubs/{club}/members/999999999".format(club=club.id),
        headers=auth_for(actor),
    )
    assert res.status_code == 404
