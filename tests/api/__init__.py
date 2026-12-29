import time

from werkzeug.datastructures import Headers

from skylines.lib.basic_auth import encode as basic_auth_encode


def auth_for(user):
    return basic_auth(user.email_address, user.original_password)


def basic_auth(email, password):
    headers = Headers()
    headers.add("Authorization", basic_auth_encode(email, password))
    return headers


def bearer_auth(access_token):
    headers = Headers()
    headers.set("Authorization", "Bearer " + access_token)
    return headers


def password_grant(client, email, password):
    response = client.post(
        "/oauth/token",
        data={"grant_type": "password", "username": email, "password": password},
    )
    assert response.status_code == 200
    return response.json


def make_access_token(app, user_id, expires_in=3600, v=None):
    payload = {"user": user_id, "exp": int(time.time()) + expires_in}
    if v is not None:
        payload["v"] = v
    return app.jws.dumps(payload).decode("ascii")
