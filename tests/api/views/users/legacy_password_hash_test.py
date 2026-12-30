# -*- coding: utf-8 -*-
"""Login with a password hash produced on Python 2.7 before the Python 3 port."""
from skylines.model import User
from tests.api import password_grant
from tests.data import add_fixtures, users

# Non-ASCII password used to build the stored hash below.
PASSWORD = u"gl\u00fcck-\u98de\u884c"

# Generated on Python 2.7 with the repo's User._hash_password:
#   salt = b"skylines-py27-legacy-hash-fixture-" + b"x" * 26
#   User._hash_password(u"gl\u00fcck-\u98de\u884c", salt=salt)
# Never a real user's hash; fixed salt so the literal stays stable.
PY27_PASSWORD_HASH = (
    u"e6207af0024ccc135beb31cdd026eeef7c0b4dcd305ccefd1fb7820305d3f1d5"
    u"96d19db8b32d944fe723652b6b27bc99c375168054371013ac20b6f8e4fe85ad"
)


def test_login_with_python27_password_hash(db_session, client):
    john = users.john()
    # Store the hash directly in the password column, bypassing the setter.
    john._password = PY27_PASSWORD_HASH
    add_fixtures(db_session, john)

    stored = User.get(john.id)
    assert stored.password == PY27_PASSWORD_HASH
    assert len(stored.password) == 128
    assert stored.validate_password(PASSWORD)
    assert not stored.validate_password(u"wrong-password")

    tokens = password_grant(client, john.email_address, PASSWORD)
    assert tokens.get(u"access_token")
    assert tokens.get(u"token_type") == u"Bearer"

    res = client.post(
        "/oauth/token",
        data={
            u"grant_type": u"password",
            u"username": john.email_address,
            u"password": u"wrong-password",
        },
    )
    assert res.status_code == 401
    assert res.json.get(u"error") == u"invalid_grant"
