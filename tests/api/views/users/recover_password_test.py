from skylines.model import RefreshToken, User
from tests.api import bearer_auth, password_grant
from tests.data import add_fixtures, users


def test_password_recovery_revokes_sessions(db_session, client):
    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)

    john.generate_recover_key("127.0.0.1")
    db_session.commit()
    recovery_key = "%x" % john.recover_key

    john_tokens = password_grant(client, john.email_address, john.original_password)
    jane_tokens = password_grant(client, jane.email_address, jane.original_password)

    assert RefreshToken.query(user_id=john.id).count() >= 1
    assert RefreshToken.query(user_id=jane.id).count() >= 1

    res = client.post(
        "/users/recover",
        json={"recoveryKey": recovery_key, "password": "recovered-password"},
    )
    assert res.status_code == 200

    john = User.get(john.id)
    assert john.token_version == 1
    assert john.recover_key is None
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
