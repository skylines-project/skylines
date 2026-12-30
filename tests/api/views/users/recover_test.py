# -*- coding: utf-8 -*-
import email
import re

try:
    from unittest.mock import MagicMock, patch
except ImportError:
    from mock import MagicMock, patch

from skylines.model import User
from tests.data import add_fixtures, users


def _as_text(value):
    if isinstance(value, bytes):
        return value.decode("ascii")
    return value


def test_recover_step1_unknown_email(db_session, client):
    add_fixtures(db_session, users.john())

    res = client.post("/users/recover", json={u"email": u"missing@example.com"})
    assert res.status_code == 422
    assert res.json == {u"error": u"email-unknown"}


def test_recover_step1_sends_mail(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)

    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post("/users/recover", json={u"email": john.email_address})

    assert res.status_code == 200
    assert res.json == {}

    smtp.sendmail.assert_called_once()
    _from_addr, to_addrs, message = smtp.sendmail.call_args[0]
    assert _as_text(to_addrs) == john.email_address

    parsed = email.message_from_string(message)
    assert _as_text(parsed["To"]) == john.email_address

    # MIMEText encodes the body as base64; decode before reading the key.
    payload = parsed.get_payload(decode=True)
    match = re.search(br"key=([0-9a-fA-F]+)", payload)
    assert match is not None
    recovery_key = match.group(1).decode("ascii")

    stored = User.get(john.id)
    assert stored.recover_key == int(recovery_key, 16)


def test_recover_step1_sends_mail_with_unicode_name(db_session, client):
    user = users.john(
        first_name=u"Jürgen",
        last_name=u"Müller",
        email_address=u"juergen.mueller@example.com",
    )
    add_fixtures(db_session, user)

    smtp = MagicMock()
    with patch("skylines.api.views.users.smtplib.SMTP", return_value=smtp):
        res = client.post("/users/recover", json={u"email": user.email_address})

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
    assert u"Jürgen Müller".encode("utf-8") in payload


def test_recover_step2_unknown_key(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)
    password_before = User.get(john.id).password

    res = client.post(
        "/users/recover",
        json={u"recoveryKey": u"deadbeef", u"password": u"new-password"},
    )
    assert res.status_code == 422
    assert res.json == {u"error": u"recovery-key-unknown"}

    stored = User.get(john.id)
    assert stored.password == password_before
    assert stored.validate_password(john.original_password)
