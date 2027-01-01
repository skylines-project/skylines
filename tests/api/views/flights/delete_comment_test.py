from tests.api import auth_for
from tests.data import add_fixtures, igcs, flights, users, flight_comments

from skylines.model import FlightComment, Event, Notification
from skylines.model.notification import create_flight_comment_notifications


def test_delete_own_comment(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    comment = flight_comments.yeah(flight=flight, user=john)
    add_fixtures(db_session, flight, comment, john)

    res = client.delete(
        "/flights/{id}/comments/{cid}".format(id=flight.id, cid=comment.id),
        headers=auth_for(john),
    )
    assert res.status_code == 200
    assert res.json == {}

    assert db_session.query(FlightComment).filter_by(id=comment.id).count() == 0


def test_delete_comment_of_other_user(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    comment = flight_comments.yeah(flight=flight, user=jane)
    add_fixtures(db_session, flight, comment, john, jane)

    # john owns the flight but did not write the comment
    res = client.delete(
        "/flights/{id}/comments/{cid}".format(id=flight.id, cid=comment.id),
        headers=auth_for(john),
    )
    assert res.status_code == 403

    assert db_session.query(FlightComment).filter_by(id=comment.id).count() == 1


def test_delete_comment_unauthenticated(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    comment = flight_comments.yeah(flight=flight, user=john)
    add_fixtures(db_session, flight, comment, john)

    res = client.delete(
        "/flights/{id}/comments/{cid}".format(id=flight.id, cid=comment.id)
    )
    assert res.status_code == 401

    assert db_session.query(FlightComment).filter_by(id=comment.id).count() == 1


def test_delete_comment_wrong_flight(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    other_flight = flights.one(igc_file=igcs.simple(owner=john, md5="other-md5"))
    comment = flight_comments.yeah(flight=flight, user=john)
    add_fixtures(db_session, flight, other_flight, comment, john)

    res = client.delete(
        "/flights/{id}/comments/{cid}".format(id=other_flight.id, cid=comment.id),
        headers=auth_for(john),
    )
    assert res.status_code == 404

    assert db_session.query(FlightComment).filter_by(id=comment.id).count() == 1


def test_delete_comment_missing(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john)

    res = client.delete(
        "/flights/{id}/comments/1000000".format(id=flight.id),
        headers=auth_for(john),
    )
    assert res.status_code == 404


def test_delete_comment_cascades_events_and_notifications(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    comment = flight_comments.yeah(flight=flight, user=jane)
    add_fixtures(db_session, flight, comment, john, jane)

    create_flight_comment_notifications(comment)
    db_session.commit()

    assert db_session.query(Event).filter_by(flight_comment_id=comment.id).count() == 1
    assert db_session.query(Notification).count() == 1

    res = client.delete(
        "/flights/{id}/comments/{cid}".format(id=flight.id, cid=comment.id),
        headers=auth_for(jane),
    )
    assert res.status_code == 200

    assert db_session.query(FlightComment).filter_by(id=comment.id).count() == 0
    assert db_session.query(Event).filter_by(flight_comment_id=comment.id).count() == 0
    assert db_session.query(Notification).count() == 0
