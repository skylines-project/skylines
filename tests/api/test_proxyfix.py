"""Tests for client IP tracking via ProxyFix and login_time updates."""

import time
from datetime import datetime

from skylines.model import User
from tests.api import password_grant
from tests.data import add_fixtures, users


def test_login_time_and_ip_updated_on_password_grant(db_session, client):
    """login_time and login_ip should be set on successful password grant."""
    john = users.john()
    add_fixtures(db_session, john)

    assert john.login_time is None
    assert john.login_ip is None

    before = datetime.utcnow()
    tokens = password_grant(client, john.email_address, john.original_password)
    after = datetime.utcnow()

    assert tokens["access_token"]

    user = User.get(john.id)
    assert user.login_time is not None
    assert before <= user.login_time <= after
    assert user.login_ip is not None


def test_login_time_not_updated_on_refresh_token(db_session, client):
    """login_time should NOT be updated on refresh_token grant (not a new login)."""
    john = users.john()
    add_fixtures(db_session, john)

    # First login
    tokens = password_grant(client, john.email_address, john.original_password)
    user = User.get(john.id)
    first_login_time = user.login_time
    assert first_login_time is not None

    time.sleep(0.1)

    # Refresh token grant
    res = client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
        },
    )
    assert res.status_code == 200

    # login_time should NOT have changed
    user = User.get(john.id)
    assert user.login_time == first_login_time


def test_proxyfix_extracts_client_ip(db_session, client):
    """With default TRUSTED_PROXY_HOPS=2, client IP is extracted from X-Forwarded-For.

    Simulates: Client (1.2.3.4) → Apache (10.0.0.1) → Caddy → Flask
    X-Forwarded-For: "1.2.3.4, 10.0.0.1" (client, apache)
    With x_for=2, ProxyFix trusts 2 hops from the right → remote_addr = 1.2.3.4
    """
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post(
        "/oauth/token",
        data={
            "grant_type": "password",
            "username": john.email_address,
            "password": john.original_password,
        },
        headers={
            "X-Forwarded-For": "1.2.3.4, 10.0.0.1",
        },
    )
    assert res.status_code == 200

    user = User.get(john.id)
    assert user.login_ip == "1.2.3.4"


def test_proxyfix_single_entry_chain(db_session, client):
    """Single-entry X-Forwarded-For with x_for=2: both hops trusted, falls back to direct peer.

    This simulates a misconfigured chain where the upstream proxy didn't
    append its own IP. In production, Caddy always appends, so XFF has 2+
    entries. With only 1 entry and x_for=2, ProxyFix trusts both the direct
    peer and the single XFF entry, leaving nothing → falls back to direct peer.
    """
    john = users.john()
    add_fixtures(db_session, john)

    res = client.post(
        "/oauth/token",
        data={
            "grant_type": "password",
            "username": john.email_address,
            "password": john.original_password,
        },
        headers={
            "X-Forwarded-For": "1.2.3.4",
        },
    )
    assert res.status_code == 200

    user = User.get(john.id)
    # x_for=2 trusts direct peer + 1 XFF entry = all hops trusted
    # → falls back to direct peer (127.0.0.1 in tests)
    assert user.login_ip == "127.0.0.1"


def test_proxyfix_no_header_uses_direct_ip(db_session, client):
    """Without X-Forwarded-For header, remote_addr is the direct peer IP."""
    john = users.john()
    add_fixtures(db_session, john)

    tokens = password_grant(client, john.email_address, john.original_password)
    assert tokens["access_token"]

    user = User.get(john.id)
    # Test client direct IP is 127.0.0.1
    assert user.login_ip == "127.0.0.1"


def test_proxyfix_middleware_unit():
    """Unit test: ProxyFix middleware correctly parses X-Forwarded-For."""
    from werkzeug.middleware.proxy_fix import ProxyFix
    from werkzeug.test import Client

    def app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [environ["REMOTE_ADDR"].encode()]

    # Simulate: client=1.2.3.4, apache=10.0.0.1, caddy=direct peer
    # X-Forwarded-For after Caddy fix: "1.2.3.4, 10.0.0.1"
    wrapped = ProxyFix(app, x_for=2, x_proto=1, x_host=1)
    client = Client(wrapped)

    body_iter, status, headers = client.get(
        "/",
        headers={"X-Forwarded-For": "1.2.3.4, 10.0.0.1"},
        environ_overrides={"REMOTE_ADDR": "172.19.0.1"},
    )
    body_str = b"".join(body_iter).decode()
    assert body_str == "1.2.3.4"


def test_proxyfix_disabled_unit():
    """Unit test: ProxyFix with x_for=0 is a no-op."""
    from werkzeug.middleware.proxy_fix import ProxyFix
    from werkzeug.test import Client

    def app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [environ["REMOTE_ADDR"].encode()]

    wrapped = ProxyFix(app, x_for=0, x_proto=0, x_host=0)
    client = Client(wrapped)

    body_iter, status, headers = client.get(
        "/",
        headers={"X-Forwarded-For": "1.2.3.4, 10.0.0.1"},
        environ_overrides={"REMOTE_ADDR": "172.19.0.1"},
    )
    body_str = b"".join(body_iter).decode()
    # x_for=0 means no trust → remote_addr unchanged
    assert body_str == "172.19.0.1"
