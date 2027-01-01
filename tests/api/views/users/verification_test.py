# -*- coding: utf-8 -*-
"""Tests for email verification flow (#2653)."""

from datetime import datetime, timedelta

try:
    from unittest.mock import MagicMock, patch
except ImportError:
    from mock import MagicMock, patch

from skylines.model import User
from tests.api import bearer_auth, password_grant
from tests.data import add_fixtures, users

# ---------------------------------------------------------------------------
# Signup creates unverified user with verification token
# ---------------------------------------------------------------------------


def test_register_creates_unverified_user(db_session, client):
    """New signups are unverified and get a verification token."""
    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post(
            "/users",
            json={
                "email": "newuser@example.com",
                "firstName": "New",
                "lastName": "User",
                "password": "secret123",
            },
        )

    assert res.status_code == 200
    user = User.get(res.json["user"]["id"])
    assert user.email_verified is False
    assert user.verification_token is not None
    assert user.verification_sent_at is not None
    smtp.sendmail.assert_called_once()


def test_register_smtp_failure_still_succeeds(db_session, client):
    """Registration succeeds even if SMTP is unavailable."""
    with patch(
        "skylines.api.views.users.smtplib.SMTP",
        side_effect=Exception("SMTP down"),
    ):
        res = client.post(
            "/users",
            json={
                "email": "newuser@example.com",
                "firstName": "New",
                "lastName": "User",
                "password": "secret123",
            },
        )

    assert res.status_code == 200
    user = User.get(res.json["user"]["id"])
    assert user.email_verified is False
    assert user.verification_token is not None


# ---------------------------------------------------------------------------
# Verification endpoint
# ---------------------------------------------------------------------------


def test_verify_email_success(db_session, client):
    """Clicking the verification link marks the user as verified."""
    user = users.john()
    user.email_verified = False
    user.generate_verification_token()
    add_fixtures(db_session, user)
    token = user.verification_token

    res = client.get("/users/verify?key={}".format(token))
    assert res.status_code == 200

    user = User.get(user.id)
    assert user.email_verified is True
    assert user.verification_token is None
    assert user.verification_sent_at is None


def test_verify_email_unknown_token(db_session, client):
    """Unknown verification token returns 422."""
    res = client.get("/users/verify?key=nonexistent_token_12345")
    assert res.status_code == 422
    assert res.json == {"error": "verification-token-unknown"}


def test_verify_email_missing_token(db_session, client):
    """Missing token parameter returns 400."""
    res = client.get("/users/verify")
    assert res.status_code == 400
    assert res.json == {"error": "invalid-request"}


def test_verify_email_already_verified(db_session, client):
    """Verifying an already-verified account returns 422."""
    user = users.john()
    user.email_verified = True
    user.generate_verification_token()
    add_fixtures(db_session, user)
    token = user.verification_token

    res = client.get("/users/verify?key={}".format(token))
    assert res.status_code == 422
    assert res.json == {"error": "already-verified"}


# ---------------------------------------------------------------------------
# Resend verification
# ---------------------------------------------------------------------------


def test_resend_verification_success(db_session, client, app):
    """Authenticated unverified user can request a resend."""
    app.config["VERIFICATION_RESEND_INTERVAL_SECONDS"] = 3600

    user = users.john()
    user.email_verified = False
    user.generate_verification_token()
    # Backdate so resend is allowed
    user.verification_sent_at = datetime.utcnow() - timedelta(hours=2)
    add_fixtures(db_session, user)
    old_token = user.verification_token

    tokens = password_grant(client, user.email_address, user.original_password)

    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post(
            "/users/resend-verification",
            headers=bearer_auth(tokens["access_token"]),
        )

    assert res.status_code == 200
    smtp.sendmail.assert_called_once()

    user = User.get(user.id)
    assert user.verification_token != old_token  # New token generated


def test_resend_verification_rate_limited(db_session, client, app):
    """Resend within the rate limit window returns 429."""
    app.config["VERIFICATION_RESEND_INTERVAL_SECONDS"] = 3600

    user = users.john()
    user.email_verified = False
    user.generate_verification_token()  # Just sent, within rate limit
    add_fixtures(db_session, user)

    tokens = password_grant(client, user.email_address, user.original_password)

    res = client.post(
        "/users/resend-verification",
        headers=bearer_auth(tokens["access_token"]),
    )

    assert res.status_code == 429
    assert res.json == {"error": "resend-too-soon"}


def test_resend_verification_already_verified(db_session, client):
    """Verified users cannot request resend."""
    user = users.john()
    user.email_verified = True
    add_fixtures(db_session, user)

    tokens = password_grant(client, user.email_address, user.original_password)

    res = client.post(
        "/users/resend-verification",
        headers=bearer_auth(tokens["access_token"]),
    )

    assert res.status_code == 422
    assert res.json == {"error": "already-verified"}


def test_resend_verification_requires_auth(db_session, client):
    """Resend requires authentication."""
    res = client.post("/users/resend-verification")
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Cleanup of unverified accounts
# ---------------------------------------------------------------------------


def test_cleanup_unverified_accounts_deletes_old(db_session, app):
    """Unverified accounts older than TTL are deleted."""
    from skylines.commands.cleanup import cleanup_unverified_accounts

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = 168  # 7 days

    # Old unverified account (should be deleted)
    old_unverified = users.john()
    old_unverified.email_verified = False
    old_unverified.created = utcnow - timedelta(days=10)

    # Recent unverified account (should be preserved)
    recent_unverified = users.jane()
    recent_unverified.email_verified = False
    recent_unverified.created = utcnow - timedelta(days=1)

    # Old verified account (should be preserved)
    old_verified = users.max()
    old_verified.email_verified = True
    old_verified.created = utcnow - timedelta(days=30)

    add_fixtures(db_session, old_unverified, recent_unverified, old_verified)
    old_id = old_unverified.id
    recent_id = recent_unverified.id
    verified_id = old_verified.id

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_unverified_accounts()

    assert count == 1
    assert User.get(old_id) is None  # Deleted
    assert User.get(recent_id) is not None  # Preserved
    assert User.get(verified_id) is not None  # Preserved


def test_cleanup_unverified_accounts_preserves_verified(db_session, app):
    """Verified accounts are never deleted regardless of age."""
    from skylines.commands.cleanup import cleanup_unverified_accounts

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = 168

    ancient_verified = users.john()
    ancient_verified.email_verified = True
    ancient_verified.created = utcnow - timedelta(days=365)
    add_fixtures(db_session, ancient_verified)
    verified_id = ancient_verified.id

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_unverified_accounts()

    assert count == 0
    assert User.get(verified_id) is not None


def test_cleanup_unverified_accounts_no_unverified(db_session, app):
    """No-op when all accounts are verified."""
    from skylines.commands.cleanup import cleanup_unverified_accounts

    utcnow = datetime(2026, 12, 15, 12, 0, 0)

    user = users.john()
    user.email_verified = True
    user.created = utcnow - timedelta(days=30)
    add_fixtures(db_session, user)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_unverified_accounts()

    assert count == 0


def test_unverified_account_ttl_rejects_invalid(app):
    """unverified_account_ttl() raises ValueError for hours < 1."""
    import pytest
    from skylines.commands.cleanup import unverified_account_ttl

    with app.app_context():
        app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = 0
        with pytest.raises(ValueError):
            unverified_account_ttl()

        app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = -1
        with pytest.raises(ValueError):
            unverified_account_ttl()

        app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = 168
        assert unverified_account_ttl() == timedelta(hours=168)
