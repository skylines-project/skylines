import pytest

from tests.data import clubs, users


@pytest.fixture(scope="function", autouse=True)
def autouse_db_session(db_session):
    pass


@pytest.fixture
def club_roles(db_session):
    def setup(role):
        club, other = clubs.sfn(), clubs.lva()
        actor = users.jane(admin=role == "admin")
        owner = actor if role == "owner" else users.john()
        member = users.max()

        clubs.commit_owner_member(db_session, club, owner, member)
        if actor.id is None:
            db_session.add(actor)
        if role in ("member", "admin"):
            actor.club_id = club.id
        db_session.add(other)
        db_session.commit()

        return club, actor, owner, member, other

    return setup
