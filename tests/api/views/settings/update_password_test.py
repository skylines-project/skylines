# -*- coding: utf-8 -*-
from skylines.model import User
from tests.api import auth_for
from tests.data import add_fixtures, users


def test_current_password_missing(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)
    password_before = User.get(john.id).password

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={u"password": u"brand-new-password"},
    )
    assert res.status_code == 422
    assert res.json == {u"error": u"current-password-missing"}

    stored = User.get(john.id)
    assert stored.password == password_before
    assert stored.validate_password(john.original_password)


def test_wrong_password(db_session, client):
    john = users.john()
    add_fixtures(db_session, john)
    password_before = User.get(john.id).password

    res = client.post(
        "/settings",
        headers=auth_for(john),
        json={
            u"password": u"brand-new-password",
            u"currentPassword": u"not-johns-password",
        },
    )
    assert res.status_code == 403
    assert res.json == {u"error": u"wrong-password"}

    stored = User.get(john.id)
    assert stored.password == password_before
    assert stored.validate_password(john.original_password)
