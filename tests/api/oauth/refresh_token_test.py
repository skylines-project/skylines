import time
from datetime import datetime, timedelta

from skylines.model import RefreshToken


def test_400_with_missing_refresh_token(client):
    response = client.post("/oauth/token", data={"grant_type": "refresh_token"})
    assert response.status_code == 400
    assert response.json.get("error") == "invalid_request"


def test_401_with_invalid_refresh_token(client):
    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": "invalid-token"},
    )
    assert response.status_code == 401
    assert response.json.get("error") == "invalid_grant"


def test_200_with_valid_refresh_token(client, app, refresh_token):
    before = int(time.time())
    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
    )
    after = int(time.time())
    assert response.status_code == 200
    assert response.json.get("access_token")
    assert response.json.get("expires_in") == 900
    assert response.json.get("token_type") == "Bearer"
    assert response.json.get("refresh_token") == refresh_token

    payload = app.jws.loads(response.json["access_token"])
    assert before + 900 <= payload["exp"] <= after + 900


def test_refresh_token_expires_after_30_days(db, refresh_token):
    token = RefreshToken.query(refresh_token=refresh_token).first()
    lifetime = token.expires_at - token.created_at
    assert abs(lifetime - timedelta(days=30)) < timedelta(seconds=1)


def test_401_with_expired_refresh_token(client, db, refresh_token):
    token = RefreshToken.query(refresh_token=refresh_token).first()
    token.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.session.commit()

    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
    )
    assert response.status_code == 401
    assert response.json.get("error") == "invalid_grant"
    assert RefreshToken.query(refresh_token=refresh_token).first() is None
