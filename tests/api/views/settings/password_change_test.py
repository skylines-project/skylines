from skylines.model import RefreshToken, User
from tests.api import auth_for, bearer_auth, make_access_token, password_grant
from tests.data import add_fixtures, users


def test_stale_token_version_rejected(db_session, client, app):
    john = users.john()
    add_fixtures(db_session, john)
    john.token_version = 2
    db_session.commit()

    token = make_access_token(app, john.id, v=1)
    res = client.get("/settings", headers=bearer_auth(token))
    assert res.status_code == 401
    assert res.json.get("error") == "invalid_token"


def test_token_without_v_works_when_token_version_is_zero(db_session, client, app):
    john = users.john()
    add_fixtures(db_session, john)
    assert john.token_version == 0

    token = make_access_token(app, john.id)
    res = client.get("/settings", headers=bearer_auth(token))
    assert res.status_code == 200


def test_expired_token_with_correct_v_rejected(db_session, client, app):
    john = users.john()
    add_fixtures(db_session, john)

    token = make_access_token(app, john.id, expires_in=-60, v=0)
    res = client.get("/settings", headers=bearer_auth(token))
    assert res.status_code == 401
    assert res.json.get("error") == "invalid_token"


def test_password_change_revokes_sessions(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)

    john_tokens = password_grant(client, john.email_address, john.original_password)
    jane_tokens = password_grant(client, jane.email_address, jane.original_password)

    assert RefreshToken.query(user_id=john.id).count() >= 1
    assert RefreshToken.query(user_id=jane.id).count() >= 1

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={
            "password": "brand-new-password",
            "currentPassword": john.original_password,
        },
    )
    assert res.status_code == 200

    john = User.get(john.id)
    assert john.token_version == 1
    assert RefreshToken.query(user_id=john.id).count() == 0

    res = client.get("/settings", headers=bearer_auth(john_tokens["access_token"]))
    assert res.status_code == 401
    assert res.json.get("error") == "invalid_token"

    res = client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": john_tokens["refresh_token"],
        },
    )
    assert res.status_code == 401
    assert res.json.get("error") == "invalid_grant"

    res = client.get("/settings", headers=bearer_auth(jane_tokens["access_token"]))
    assert res.status_code == 200

    res = client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": jane_tokens["refresh_token"],
        },
    )
    assert res.status_code == 200
    assert res.json.get("access_token")
