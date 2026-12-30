# -*- coding: utf-8 -*-
from skylines.model import Event, Follower, Notification
from tests.api import auth_for
from tests.data import add_fixtures, users


def test_followers_and_following_lists(db_session, client):
    john = users.john()
    jane = users.jane()
    max_user = users.max()
    add_fixtures(db_session, john, jane, max_user)

    Follower.follow(jane, john)
    Follower.follow(max_user, john)
    Follower.follow(john, jane)
    db_session.commit()

    res = client.get("/users/{id}/followers".format(id=john.id))
    assert res.status_code == 200
    assert [f[u"name"] for f in res.json[u"followers"]] == [
        u"Jane Doe",
        u"Max Mustermann",
    ]
    assert all(u"currentUserFollows" not in f for f in res.json[u"followers"])

    res = client.get("/users/{id}/following".format(id=john.id))
    assert res.status_code == 200
    assert res.json[u"following"] == [
        {
            u"id": jane.id,
            u"name": u"Jane Doe",
            u"club": None,
        }
    ]


def test_followers_include_current_user_follows(db_session, client):
    john = users.john()
    jane = users.jane()
    max_user = users.max()
    add_fixtures(db_session, john, jane, max_user)

    Follower.follow(jane, john)
    Follower.follow(max_user, john)
    Follower.follow(jane, max_user)
    db_session.commit()

    res = client.get("/users/{id}/followers".format(id=john.id), headers=auth_for(jane))
    assert res.status_code == 200
    by_id = {f[u"id"]: f for f in res.json[u"followers"]}
    assert by_id[jane.id][u"currentUserFollows"] is False
    assert by_id[max_user.id][u"currentUserFollows"] is True


def test_follow_creates_notification(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)

    res = client.get("/users/{id}/follow".format(id=jane.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json == {}

    assert Follower.follows(john, jane)

    events = Event.query(type=Event.Type.FOLLOWER).all()
    assert len(events) == 1
    assert events[0].actor_id == john.id
    assert events[0].user_id == jane.id

    notes = Notification.query(recipient=jane).all()
    assert len(notes) == 1
    assert notes[0].event_id == events[0].id


def test_unfollow(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)
    Follower.follow(john, jane)
    db_session.commit()
    assert Follower.follows(john, jane)

    res = client.get("/users/{id}/unfollow".format(id=jane.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json == {}
    assert not Follower.follows(john, jane)


def test_follow_requires_authentication(db_session, client):
    jane = users.jane()
    add_fixtures(db_session, jane)

    res = client.get("/users/{id}/follow".format(id=jane.id))
    assert res.status_code == 401
