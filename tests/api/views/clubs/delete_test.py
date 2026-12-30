# -*- coding: utf-8 -*-
import pytest

from skylines.model import Club, Event, Flight, User
from skylines.model.notification import create_club_join_event
from tests.api import auth_for
from tests.data import flights, igcs


@pytest.mark.parametrize(
    "role,allowed",
    [("owner", True), ("member", False), ("admin", True), ("unrelated", False)],
)
def test_disband_club(db_session, client, club_roles, role, allowed):
    club, actor, owner, member, other = club_roles(role)
    flight = flights.one(igc_file=igcs.simple(owner=member), club=club)
    db_session.add(flight)
    db_session.commit()
    create_club_join_event(club.id, member)
    db_session.commit()

    club_id, actor_id, owner_id, member_id, flight_id = (
        club.id,
        actor.id,
        owner.id,
        member.id,
        flight.id,
    )
    club.members
    club.flights

    res = client.delete("/clubs/{id}".format(id=club_id), headers=auth_for(actor))

    assert res.status_code == (200 if allowed else 403)
    db_session.expire_all()
    if allowed:
        assert Club.get(club_id) is None
        assert User.get(actor_id) is not None
        assert User.get(owner_id) is not None
        assert User.get(member_id) is not None
        assert User.get(actor_id).club_id is None
        assert User.get(owner_id).club_id is None
        assert User.get(member_id).club_id is None
        assert Flight.get(flight_id) is not None
        assert Flight.get(flight_id).club_id is None
        assert Event.query(club_id=club_id).count() == 0
    else:
        assert Club.get(club_id) is not None
        assert User.get(member_id).club_id == club_id
        assert Flight.get(flight_id).club_id == club_id
        assert Event.query(club_id=club_id).count() == 1


def test_disbanded_flights_move_to_next_club(db_session, client, club_roles):
    club, actor, owner, member, other = club_roles("owner")
    flight = flights.one(igc_file=igcs.simple(owner=member), club=club)
    db_session.add(flight)
    db_session.commit()

    res = client.delete("/clubs/{id}".format(id=club.id), headers=auth_for(actor))
    assert res.status_code == 200
    db_session.expire_all()
    assert Flight.get(flight.id).club_id is None
    assert User.get(member.id).club_id is None

    res = client.post("/settings", headers=auth_for(member), json={"clubId": other.id})
    assert res.status_code == 200
    assert User.get(member.id).club_id == other.id
    assert Flight.get(flight.id).club_id == other.id


def test_disbanded_flights_move_to_registered_club(db_session, client, club_roles):
    club, actor, owner, member, other = club_roles("owner")
    flight = flights.one(igc_file=igcs.simple(owner=actor), club=club)
    db_session.add(flight)
    db_session.commit()

    res = client.delete("/clubs/{id}".format(id=club.id), headers=auth_for(actor))
    assert res.status_code == 200
    db_session.expire_all()
    assert Flight.get(flight.id).club_id is None

    res = client.put(
        "/clubs", headers=auth_for(actor), json={"name": "Registered Club"}
    )
    assert res.status_code == 200
    club_id = res.json["id"]
    assert Club.get(club_id).owner_id == actor.id
    assert User.get(actor.id).club_id == club_id
    assert Flight.get(flight.id).club_id == club_id


def test_owner_can_switch_after_disband(db_session, client, club_roles):
    club, actor, owner, member, other = club_roles("owner")

    res = client.delete("/clubs/{id}".format(id=club.id), headers=auth_for(actor))
    assert res.status_code == 200

    res = client.post("/settings", headers=auth_for(actor), json={"clubId": other.id})
    assert res.status_code == 200
    assert User.get(actor.id).club_id == other.id
