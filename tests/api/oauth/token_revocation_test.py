def test_400_with_missing_token(client):
    response = client.post("/oauth/revoke")
    assert response.status_code == 400
    assert response.json.get("error") == "invalid_request"


def test_200_with_unknown_token(client):
    response = client.post("/oauth/revoke", data={"token": "invalid-token"})
    assert response.status_code == 200


def test_200_with_access_token(client, access_token):
    response = client.post("/oauth/revoke", data={"token": access_token})
    assert response.status_code == 200


def test_200_with_already_revoked_refresh_token(client, refresh_token):
    response = client.post("/oauth/revoke", data={"token": refresh_token})
    assert response.status_code == 200

    response = client.post("/oauth/revoke", data={"token": refresh_token})
    assert response.status_code == 200


def test_200_with_valid_refresh_token(client, refresh_token):
    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
    )
    assert response.status_code == 200
    assert response.json.get("access_token")
    assert response.json.get("expires_in")
    assert response.json.get("token_type") == "Bearer"
    assert response.json.get("refresh_token") == refresh_token

    response = client.post("/oauth/revoke", data={"token": refresh_token})
    assert response.status_code == 200

    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
    )
    assert response.status_code == 401
    assert response.json.get("error") == "invalid_grant"


def test_revoking_one_refresh_token_leaves_other_working(client):
    first = client.post(
        "/oauth/token",
        data={
            "grant_type": "password",
            "username": "test@foo.com",
            "password": "secret123",
        },
    )
    assert first.status_code == 200
    first_refresh = first.json.get("refresh_token")

    second = client.post(
        "/oauth/token",
        data={
            "grant_type": "password",
            "username": "test@foo.com",
            "password": "secret123",
        },
    )
    assert second.status_code == 200
    second_refresh = second.json.get("refresh_token")
    assert first_refresh != second_refresh

    response = client.post("/oauth/revoke", data={"token": first_refresh})
    assert response.status_code == 200

    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": first_refresh},
    )
    assert response.status_code == 401
    assert response.json.get("error") == "invalid_grant"

    response = client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": second_refresh},
    )
    assert response.status_code == 200
    assert response.json.get("access_token")
