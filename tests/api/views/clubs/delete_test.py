# -*- coding: utf-8 -*-
import pytest

from skylines.database import db
from skylines.model import Club, Event, Flight, User
from skylines.model.notification import create_club_join_event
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
    current_owner = actor if role in ("owner", "owner_left") else owner
    return club, actor, member, current_owner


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
def test_disband_club(db_session, client, role, allowed):
    club, actor, member, owner = _setup(db_session, role)
    flight = flights.one(igc_file=igcs.simple(owner=member), club=club)
    db_session.add(flight)
    db_session.commit()
    create_club_join_event(club.id, member)
    db_session.commit()

    club_id, member_id, owner_id, flight_id = club.id, member.id, owner.id, flight.id
    # Keep members and flights in the session so ORM delete has to handle them.
    Club.get(club_id).members
    Club.get(club_id).flights

    headers = {} if role == "signed_out" else auth_for(actor)
    res = client.delete("/clubs/{id}".format(id=club_id), headers=headers)

    if allowed:
        assert res.status_code == 200
        db.session.expire_all()
        assert Club.get(club_id) is None
        assert User.get(member_id) is not None
        assert User.get(owner_id) is not None
        assert User.get(member_id).club_id is None
        assert User.get(owner_id).club_id is None
        stored_flight = Flight.get(flight_id)
        assert stored_flight is not None
        assert stored_flight.club_id is None
        assert Event.query().filter_by(club_id=club_id).count() == 0
    else:
        assert res.status_code == (401 if role == "signed_out" else 403)
        assert Club.get(club_id) is not None
        assert User.get(member_id).club_id == club_id
        assert Flight.get(flight_id).club_id == club_id
