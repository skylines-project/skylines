from pytest_voluptuous import S
from voluptuous.validators import ExactSequence, Datetime

from skylines.model.notification import create_follower_notification

from tests.api import auth_for
from tests.data import users


def test_list_all(db_session, client):
    john = users.john()
    jane = users.jane()
    max = users.max()

    create_follower_notification(john, jane)
    create_follower_notification(john, max)
    create_follower_notification(jane, max)

    db_session.commit()

    res = client.get("/notifications", headers=auth_for(john))
    assert res.status_code == 200
    assert res.json == S(
        {
            "events": ExactSequence(
                [
                    {
                        "actor": {"id": int, "name": "Max Mustermann"},
                        "id": int,
                        "time": Datetime("%Y-%m-%dT%H:%M:%S.%f+00:00"),
                        "type": "follower",
                        "unread": True,
                        "user": {"id": int, "name": "John Doe"},
                    },
                    {
                        "actor": {"id": int, "name": "Jane Doe"},
                        "id": int,
                        "time": Datetime("%Y-%m-%dT%H:%M:%S.%f+00:00"),
                        "type": "follower",
                        "unread": True,
                        "user": {"id": int, "name": "John Doe"},
                    },
                ]
            )
        }
    )


def test_invalid_paging(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    for query in ("page=0", "page=-1", "per_page=-1", "per_page=0"):
        res = client.get("/notifications?" + query, headers=auth_for(john))
        assert res.status_code == 400
