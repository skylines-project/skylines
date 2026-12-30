# -*- coding: utf-8 -*-
from skylines.model import Event, User
from tests.api import password_grant


def test_register_with_non_ascii_name(db_session, client):
    password = u"secret123"
    res = client.post(
        "/users",
        json={
            u"email": u"hans@example.com",
            u"firstName": u"J\u00f6rg",
            u"lastName": u"M\u00fcller",
            u"password": password,
        },
    )
    assert res.status_code == 200
    assert res.json[u"user"][u"firstName"] == u"J\u00f6rg"
    assert res.json[u"user"][u"lastName"] == u"M\u00fcller"
    assert res.json[u"user"][u"name"] == u"J\u00f6rg M\u00fcller"
    assert res.json[u"user"][u"id"]

    stored = User.get(res.json[u"user"][u"id"])
    assert stored.email_address == u"hans@example.com"
    assert stored.first_name == u"J\u00f6rg"
    assert stored.last_name == u"M\u00fcller"
    assert stored.validate_password(password)
    assert Event.query(type=Event.Type.NEW_USER, actor_id=stored.id).count() == 1

    tokens = password_grant(client, u"hans@example.com", password)
    assert tokens.get(u"access_token")


def test_register_invalid_request(client):
    res = client.post("/users", data="foobar?")
    assert res.status_code == 400
    assert res.json == {u"error": u"invalid-request"}


def test_register_validation_failed(db_session, client):
    res = client.post(
        "/users",
        json={
            u"email": u"not-an-email",
            u"firstName": u"",
            u"lastName": u"Doe",
            u"password": u"short",
        },
    )
    assert res.status_code == 422
    assert res.json[u"error"] == u"validation-failed"
    fields = res.json[u"fields"]
    assert u"email" in fields
    assert u"firstName" in fields
    assert u"password" in fields
    assert User.query().count() == 0


def test_register_missing_fields(db_session, client):
    res = client.post("/users", json={u"email": u"solo@example.com"})
    assert res.status_code == 422
    assert res.json[u"error"] == u"validation-failed"
    fields = res.json[u"fields"]
    assert u"firstName" in fields
    assert u"lastName" in fields
    assert u"password" in fields
    assert User.query().count() == 0
