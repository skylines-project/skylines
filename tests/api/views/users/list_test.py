from tests.data import add_fixtures, users, clubs


def test_list_users(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    res = client.get("/users/")
    assert res.status_code == 200
    assert res.json == {
        u"users": [{u"id": john.id, u"name": u"John Doe", u"club": None}]
    }


def test_with_club(db_session, client):
    john = users.john(club=clubs.lva())
    add_fixtures(db_session, john)

    res = client.get("/users")
    assert res.status_code == 200
    assert res.json == {
        u"users": [
            {
                u"id": john.id,
                u"name": u"John Doe",
                u"club": {u"id": john.club.id, u"name": u"LV Aachen"},
            }
        ]
    }


def test_with_club_parameter(db_session, client):
    john = users.john(club=clubs.lva())
    add_fixtures(db_session, john, users.jane(), users.max())

    res = client.get("/users")
    assert res.status_code == 200
    assert len(res.json["users"]) == 3

    res = client.get("/users?club={club}".format(club=john.club.id))
    assert res.status_code == 200
    assert len(res.json["users"]) == 1
    assert res.json == {u"users": [{u"id": john.id, u"name": u"John Doe"}]}

    res = client.get("/users?club=")
    assert res.status_code == 200
    assert len(res.json["users"]) == 3

    res = client.get("/users?club=invalid")
    assert res.status_code == 400
    assert res.json == {u"error": u"invalid-request"}


def test_club_parameter_boundaries(db_session, client):
    for value in ("0", "-1", "2147483648", "99999999999999"):
        res = client.get("/users?club={club}".format(club=value))
        assert res.status_code == 400
        assert res.json == {u"error": u"invalid-request"}

    for value in ("1", "2147483647"):
        res = client.get("/users?club={club}".format(club=value))
        assert res.status_code == 200
        assert res.json == {u"users": []}
