# coding=utf-8
from tests.data import add_fixtures, users, clubs, airports


def test_search(db_session, client):
    edka = airports.merzbrueck()
    lva = clubs.lva()

    add_fixtures(
        db_session,
        users.john(),
        users.jane(),
        lva,
        clubs.sfn(),
        edka,
        airports.meiersberg(),
    )

    res = client.get("/search?text=aachen")
    assert res.status_code == 200
    assert res.json == {
        "results": [
            {
                "id": edka.id,
                "type": "airport",
                "name": "Aachen Merzbruck",
                "icao": "EDKA",
                "frequency": "122.875",
            },
            {
                "id": lva.id,
                "type": "club",
                "name": "LV Aachen",
                "website": "http://www.lv-aachen.de",
            },
        ]
    }


def test_search_doe(db_session, client):
    john = users.john()
    jane = users.jane()

    add_fixtures(
        db_session,
        john,
        jane,
        clubs.lva(),
        clubs.sfn(),
        airports.merzbrueck(),
        airports.meiersberg(),
    )

    res = client.get("/search?text=doe")
    assert res.status_code == 200
    assert res.json == {
        "results": [
            {"id": jane.id, "type": "user", "name": "Jane Doe"},
            {"id": john.id, "type": "user", "name": "John Doe"},
        ]
    }


def test_search_with_umlauts(db_session, client):
    john = users.john(last_name=u"Müller")

    add_fixtures(db_session, john)

    res = client.get(u"/search?text=M%C3%BCll")
    assert res.status_code == 200
    assert res.json == {
        "results": [{"id": john.id, "type": "user", "name": u"John Müller"}]
    }


def test_missing_search_text(client):
    res = client.get("/search")
    assert res.status_code == 200
    assert res.json == {"results": []}


def test_search_type_and_id_filters(db_session, client):
    # Explicit ids so ids: filters cannot collide across user/club/airport sequences
    john = users.john(id=101)
    jane = users.jane(id=102)
    jurgen = users.john(
        id=103,
        first_name=u"Jürgen",
        last_name=u"Müller",
        email_address=u"juergen@example.com",
    )
    lva = clubs.lva(id=201)
    sfn = clubs.sfn(id=202)
    edka = airports.merzbrueck(id=301)
    add_fixtures(db_session, john, jane, jurgen, lva, sfn, edka)

    res = client.get("/search?text=type:club")
    assert res.status_code == 200
    assert res.json == {
        "results": [
            {
                "id": lva.id,
                "type": "club",
                "name": "LV Aachen",
                "website": "http://www.lv-aachen.de",
            },
            {
                "id": sfn.id,
                "type": "club",
                "name": "Sportflug Niederberg",
            },
        ]
    }

    res = client.get("/search?text=types:user,club")
    assert res.status_code == 200
    types = {item["type"] for item in res.json["results"]}
    assert types == {"user", "club"}
    assert all(item["type"] != "airport" for item in res.json["results"])

    res = client.get("/search?text=ids:101,201")
    assert res.status_code == 200
    assert {(item["type"], item["id"]) for item in res.json["results"]} == {
        ("user", 101),
        ("club", 201),
    }

    res = client.get("/search?text=id:101")
    assert res.status_code == 200
    assert res.json == {"results": [{"id": 101, "type": "user", "name": "John Doe"}]}

    res = client.get("/search?text=type:club+aachen")
    assert res.status_code == 200
    assert res.json == {
        "results": [
            {
                "id": lva.id,
                "type": "club",
                "name": "LV Aachen",
                "website": "http://www.lv-aachen.de",
            }
        ]
    }

    res = client.get("/search", query_string={"text": u"type:user Müller"})
    assert res.status_code == 200
    assert res.json == {
        "results": [{"id": 103, "type": "user", "name": u"Jürgen Müller"}]
    }
