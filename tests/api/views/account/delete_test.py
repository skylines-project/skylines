from tests.api import auth_for


def test_delete_account(client, test_user):
    res = client.get("/users/{id}".format(id=test_user.id))
    assert res.status_code == 200

    res = client.delete(
        "/account",
        headers=auth_for(test_user),
        json={"password": test_user.original_password},
    )
    assert res.status_code == 200
    assert res.json == {}

    res = client.get("/users/{id}".format(id=test_user.id))
    assert res.status_code == 404


def test_delete_account_with_wrong_password(client, test_user):
    res = client.delete(
        "/account", headers=auth_for(test_user), json={"password": "wrong-password"}
    )
    assert res.status_code == 403


def test_delete_account_with_missing_password(client, test_user):
    res = client.delete("/account", headers=auth_for(test_user))
    assert res.status_code == 400


def test_delete_account_without_authentication(client):
    res = client.delete("/account")
    assert res.status_code == 401


def test_delete_account_invalidates_auth_tokens(client, test_user):
    res = client.get("/settings", headers=auth_for(test_user))
    assert res.status_code == 200

    res = client.delete(
        "/account",
        headers=auth_for(test_user),
        json={"password": test_user.original_password},
    )
    assert res.status_code == 200
    assert res.json == {}

    res = client.get("/settings", headers=auth_for(test_user))
    assert res.status_code == 401


def test_delete_account_blocked_by_club_ownership(db_session, client, test_user):
    """Account deletion is blocked if user owns a club."""
    from skylines.model import Club

    club = Club(name="Test Club", owner_id=test_user.id)
    db_session.add(club)
    db_session.commit()

    res = client.delete(
        "/account",
        headers=auth_for(test_user),
        json={"password": test_user.original_password},
    )
    assert res.status_code == 422
    assert res.json["error"] == "account-deletion-blocked"
    assert "club" in res.json["message"].lower()

    # User should still exist
    res = client.get("/users/{id}".format(id=test_user.id))
    assert res.status_code == 200


def test_delete_account_allows_non_owner_club_member(db_session, client, test_user):
    """Account deletion works if user is a member but not owner of a club."""
    from skylines.model import Club
    from tests.data import users

    other = users.jane()
    db_session.add(other)
    db_session.commit()

    club = Club(name="Test Club", owner_id=other.id)
    db_session.add(club)
    db_session.commit()

    test_user.club_id = club.id
    db_session.commit()

    res = client.delete(
        "/account",
        headers=auth_for(test_user),
        json={"password": test_user.original_password},
    )
    assert res.status_code == 200
