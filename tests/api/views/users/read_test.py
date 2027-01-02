from skylines.model import Follower
from tests.api import auth_for
from tests.data import add_fixtures, users


def test_read_user(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.get("/users/{id}".format(id=john.id))
    assert res.status_code == 200
    assert res.json == {
        "id": john.id,
        "firstName": "John",
        "lastName": "Doe",
        "name": "John Doe",
        "club": None,
        "trackingCallsign": None,
        "trackingDelay": 0,
        "followers": 0,
        "following": 0,
    }


def test_read_own_profile_includes_email(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.get("/users/{id}".format(id=john.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json["email"] == john.email_address


def test_read_other_profile_omits_email(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)

    res = client.get("/users/{id}".format(id=jane.id), headers=auth_for(john))
    assert res.status_code == 200
    assert "email" not in res.json


def test_following(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)
    Follower.follow(john, jane)

    res = client.get("/users/{id}".format(id=john.id))
    assert res.status_code == 200
    assert res.json["following"] == 1

    res = client.get("/users/{id}".format(id=jane.id))
    assert res.status_code == 200
    assert res.json["followers"] == 1
    assert "followed" not in res.json

    res = client.get("/users/{id}".format(id=jane.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json["followers"] == 1
    assert res.json["followed"] == True


def test_read_missing_user(client):
    res = client.get("/users/1000000000000")
    assert res.status_code == 404


def test_read_user_with_invalid_id(client):
    res = client.get("/users/abc")
    assert res.status_code == 404
