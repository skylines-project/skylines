import pytest


@pytest.mark.parametrize(
    "path,kwargs",
    [
        ("/users", {"data": "not-json"}),
        ("/users/recover", {"json": {}}),
        ("/users/resend-verification", {}),
        ("/users/check-email", {"json": {}}),
        ("/oauth/token", {"data": {}}),
    ],
)
def test_auth_endpoints_are_rate_limited(client, path, kwargs):
    responses = [client.post(path, **kwargs) for _ in range(6)]

    assert all(response.status_code != 429 for response in responses[:5])
    assert responses[5].status_code == 429
    assert responses[5].json == {"error": "rate-limit-exceeded"}


def test_rate_limit_is_per_client_ip(client):
    def post(ip):
        return client.post(
            "/users/check-email",
            json={},
            environ_overrides={"REMOTE_ADDR": ip},
        )

    for _ in range(5):
        assert post("192.0.2.1").status_code == 400

    assert post("192.0.2.1").status_code == 429
    assert post("192.0.2.2").status_code == 400
