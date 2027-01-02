# -*- coding: utf-8 -*-
import email
import re
from datetime import datetime

try:
    from unittest.mock import MagicMock, patch
except ImportError:
    from mock import MagicMock, patch

from skylines.model import User
from tests.api import auth_for
from tests.data import add_fixtures, users


def _as_text(value):
    if isinstance(value, bytes):
        return value.decode("ascii")
    return value


def test_recover_step1_unknown_email(db_session, client):
    """Unknown emails get the same response as known ones (no enumeration)."""
    add_fixtures(db_session, users.john())

    res = client.post("/users/recover", json={"email": "missing@example.com"})
    assert res.status_code == 200
    assert res.json == {}


def test_recover_step1_admin_gets_no_recovery_url(db_session, client):
    """Admins get the same generic response; no recovery URL is exposed."""
    john = users.john()
    admin = users.test_admin()
    add_fixtures(db_session, john, admin)

    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post(
            "/users/recover",
            json={"email": john.email_address},
            headers=auth_for(admin),
        )

    assert res.status_code == 200
    assert res.json == {}
    smtp.sendmail.assert_called_once()


def test_recover_step1_sends_mail(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post("/users/recover", json={"email": john.email_address})

    assert res.status_code == 200
    assert res.json == {}

    smtp.sendmail.assert_called_once()
    _from_addr, to_addrs, message = smtp.sendmail.call_args[0]
    assert _as_text(to_addrs) == john.email_address

    parsed = email.message_from_string(message)
    assert _as_text(parsed["To"]) == john.email_address

    # MIMEText encodes the body as base64; decode before reading the key.
    payload = parsed.get_payload(decode=True)
    match = re.search(rb"key=([A-Za-z0-9_-]+)", payload)
    assert match is not None
    recovery_key = match.group(1).decode("ascii")

    stored = User.get(john.id)
    assert stored.recover_key == recovery_key


def test_recover_step1_sends_mail_with_unicode_name(db_session, client):
    user = users.john(
        first_name="Jürgen",
        last_name="Müller",
        email_address="juergen.mueller@example.com",
    )
    add_fixtures(db_session, user)

    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post("/users/recover", json={"email": user.email_address})

    assert res.status_code == 200
    assert res.json == {}

    smtp.sendmail.assert_called_once()
    from_addr, to_addrs, message = smtp.sendmail.call_args[0]
    assert _as_text(from_addr) == "SkyLines <no-reply@skylines.aero>"
    assert _as_text(to_addrs) == user.email_address

    parsed = email.message_from_string(message)
    assert _as_text(parsed["From"]) == "SkyLines <no-reply@skylines.aero>"
    assert _as_text(parsed["To"]) == user.email_address
    assert _as_text(parsed["Subject"]) == "SkyLines password recovery"

    payload = parsed.get_payload(decode=True)
    assert "Jürgen Müller".encode("utf-8") in payload


def test_recover_step2_unknown_key(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)
    password_before = User.get(john.id).password

    res = client.post(
        "/users/recover",
        json={"recoveryKey": "deadbeef", "password": "new-password"},
    )
    assert res.status_code == 422
    assert res.json == {"error": "recovery-key-unknown"}

    stored = User.get(john.id)
    assert stored.password == password_before
    assert stored.validate_password(john.original_password)


def test_recover_step2_expired_key(db_session, client, app):
    """Expired recovery keys are rejected with recovery-key-expired."""
    from datetime import datetime, timedelta

    john = users.john()
    john.generate_recover_key("127.0.0.1")
    # Backdate the key beyond the TTL
    john.recover_time = datetime.utcnow() - timedelta(hours=48)
    add_fixtures(db_session, john)
    recovery_key = john.recover_key
    password_before = User.get(john.id).password

    app.config["RECOVERY_KEY_TTL_HOURS"] = 24

    res = client.post(
        "/users/recover",
        json={"recoveryKey": recovery_key, "password": "new-password"},
    )
    assert res.status_code == 422
    assert res.json == {"error": "recovery-key-expired"}

    stored = User.get(john.id)
    assert stored.password == password_before
    assert stored.validate_password(john.original_password)
    # Key should be cleared after expiry rejection
    assert stored.recover_key is None
    assert stored.recover_time is None


def test_recover_step2_valid_key_within_ttl(db_session, client, app):
    """Recovery keys within TTL are accepted."""
    john = users.john()
    john.generate_recover_key("127.0.0.1")
    add_fixtures(db_session, john)
    recovery_key = john.recover_key

    app.config["RECOVERY_KEY_TTL_HOURS"] = 24

    res = client.post(
        "/users/recover",
        json={"recoveryKey": recovery_key, "password": "new-password"},
    )
    assert res.status_code == 200

    stored = User.get(john.id)
    assert stored.validate_password("new-password")
    assert stored.recover_key is None
    assert stored.recover_time is None
    assert stored.recover_ip is None


def test_recover_step2_legacy_hex_key(db_session, client, app):
    """Pre-migration hex keys (from to_hex() migration) still work.

    The migration converts old integer keys to lowercase hex strings via
    PostgreSQL to_hex(), matching the old %x email link format.
    """
    john = users.john()
    # Simulate a pre-migration key: integer 0x1a2b3c converted via to_hex()
    john.recover_key = "1a2b3c"
    john.recover_time = datetime.utcnow()
    john.recover_ip = "127.0.0.1"
    add_fixtures(db_session, john)

    app.config["RECOVERY_KEY_TTL_HOURS"] = 24

    res = client.post(
        "/users/recover",
        json={"recoveryKey": "1a2b3c", "password": "new-password"},
    )
    assert res.status_code == 200

    stored = User.get(john.id)
    assert stored.validate_password("new-password")
    assert stored.recover_key is None
