from tests.api import auth_for
from tests.data import add_fixtures, igcs, flights, users

from skylines.model import Flight, IGCFile


def test_assigned_pilot_who_is_not_owner_cannot_delete(db_session, client):
    john = users.john()
    jane = users.jane()
    igc = igcs.simple(owner=john)
    flight = flights.one(igc_file=igc, pilot=jane)
    add_fixtures(db_session, flight, john, jane)

    res = client.delete("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 403

    assert db_session.query(Flight).filter_by(id=flight.id).count() == 1
    assert db_session.query(IGCFile).filter_by(id=igc.id).count() == 1


def test_owner_can_delete(db_session, client):
    john = users.john()
    igc = igcs.simple(owner=john)
    flight = flights.one(igc_file=igc)
    add_fixtures(db_session, flight, john)

    flight_id = flight.id
    igc_id = igc.id

    res = client.delete("/flights/{id}".format(id=flight_id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json == {}

    assert db_session.query(Flight).filter_by(id=flight_id).count() == 0
    assert db_session.query(IGCFile).filter_by(id=igc_id).count() == 0
