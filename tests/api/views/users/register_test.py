# -*- coding: utf-8 -*-
from skylines.model import Event, User
from tests.api import password_grant
from tests.data import users


def test_register_with_non_ascii_name(db_session, client):
    password = "secret123"
    res = client.post(
        "/users",
        json={
            "email": "hans@example.com",
            "firstName": "J\u00f6rg",
            "lastName": "M\u00fcller",
            "password": password,
        },
    )
    assert res.status_code == 200
    assert res.json["user"]["firstName"] == "J\u00f6rg"
    assert res.json["user"]["lastName"] == "M\u00fcller"
    assert res.json["user"]["name"] == "J\u00f6rg M\u00fcller"
    assert res.json["user"]["id"]

    stored = User.get(res.json["user"]["id"])
    assert stored.email_address == "hans@example.com"
    assert stored.first_name == "J\u00f6rg"
    assert stored.last_name == "M\u00fcller"
    assert stored.validate_password(password)
    assert Event.query(type=Event.Type.NEW_USER, actor_id=stored.id).count() == 1

    tokens = password_grant(client, "hans@example.com", password)
    assert tokens.get("access_token")


def test_register_invalid_request(client):
    res = client.post("/users", data="foobar?")
    assert res.status_code == 400
    assert res.json == {"error": "invalid-request"}


def test_register_validation_failed(db_session, client):
    res = client.post(
        "/users",
        json={
            "email": "not-an-email",
            "firstName": "",
            "lastName": "Doe",
            "password": "short",
        },
    )
    assert res.status_code == 422
    assert res.json["error"] == "validation-failed"
    fields = res.json["fields"]
    assert "email" in fields
    assert "firstName" in fields
    assert "password" in fields
    assert User.query().count() == 0


def test_register_missing_fields(db_session, client):
    res = client.post("/users", json={"email": "solo@example.com"})
    assert res.status_code == 422
    assert res.json["error"] == "validation-failed"
    fields = res.json["fields"]
    assert "firstName" in fields
    assert "lastName" in fields
    assert "password" in fields
    assert User.query().count() == 0


def test_register_duplicate_email(db_session, client):
    """Registering with an existing email returns 422, not a 500.

    Fixes https://github.com/skylines-project/skylines/issues/2781.
    """
    existing = users.john()
    db_session.add(existing)
    db_session.commit()

    res = client.post(
        "/users",
        json={
            "email": existing.email_address,
            "firstName": "Jane",
            "lastName": "Doe",
            "password": "secret123",
        },
    )
    assert res.status_code == 422
    assert res.json == {"error": "email-exists-already"}
    assert User.query().count() == 1


def test_register_duplicate_email_case_insensitive(db_session, client):
    """Email matching is case-insensitive (matches the DB lower() index).

    The app-level check must catch what the DB unique index would catch.
    """
    existing = users.john()
    db_session.add(existing)
    db_session.commit()

    res = client.post(
        "/users",
        json={
            "email": existing.email_address.upper(),
            "firstName": "Jane",
            "lastName": "Doe",
            "password": "secret123",
        },
    )
    assert res.status_code == 422
    assert res.json == {"error": "email-exists-already"}
    assert User.query().count() == 1
