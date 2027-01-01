from tests.api import auth_for
from tests.data import add_fixtures, igcs, flights, users, flight_comments


def test_create(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    comment = flight_comments.yeah(flight=flight)
    add_fixtures(db_session, flight, comment, john)

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json["comments"] == [{"id": comment.id, "user": None, "text": "Yeah!"}]

    res = client.post(
        "/flights/{id}/comments".format(id=flight.id),
        headers=auth_for(john),
        json={"text": "foobar"},
    )
    assert res.status_code == 200
    new_comment_id = res.json["id"]

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json["comments"] == [
        {"id": comment.id, "user": None, "text": "Yeah!"},
        {
            "id": new_comment_id,
            "user": {"id": john.id, "name": "John Doe"},
            "text": "foobar",
        },
    ]


def test_unauthenticated(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    comment = flight_comments.yeah(flight=flight)
    add_fixtures(db_session, flight, comment)

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json["comments"] == [{"id": comment.id, "user": None, "text": "Yeah!"}]

    res = client.post(
        "/flights/{id}/comments".format(id=flight.id), json={"text": "foobar"}
    )
    assert res.status_code == 401
    assert res.json == {
        "error": "invalid_token",
        "message": "Bearer token not found.",
    }

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json["comments"] == [{"id": comment.id, "user": None, "text": "Yeah!"}]


def test_missing_flight(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post(
        "/flights/{id}/comments".format(id=1000000),
        headers=auth_for(john),
        json={"text": "foobar"},
    )
    assert res.status_code == 404
    assert res.json == {
        "message": "Sorry, there is no such record (1000000) in our database."
    }


def test_validation_error(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john)

    res = client.post(
        "/flights/{id}/comments".format(id=flight.id), headers=auth_for(john), json={}
    )
    assert res.status_code == 422
    assert res.json == {
        "error": "validation-failed",
        "fields": {"text": ["Missing data for required field."]},
    }


def test_invalid_data(db_session, client):
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight, john)

    res = client.post(
        "/flights/{id}/comments".format(id=flight.id),
        headers=auth_for(john),
        data="foobar?",
    )
    assert res.status_code == 400
    assert res.json == {"error": "invalid-request"}
