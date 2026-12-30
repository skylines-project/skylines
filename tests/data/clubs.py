from datetime import datetime

from skylines.model import Club


def lva(**kwargs):
    return Club(
        name=u"LV Aachen",
        website=u"http://www.lv-aachen.de",
        time_created=datetime(2015, 12, 24, 12, 34, 56),
    ).apply_kwargs(kwargs)


def sfn(**kwargs):
    return Club(
        name=u"Sportflug Niederberg", time_created=datetime(2017, 1, 1, 12, 34, 56)
    ).apply_kwargs(kwargs)


def commit_owner_member(db_session, club, owner, *members):
    """Persist a club whose owner and extra users are current members.

    Club.owner_id and User.club_id form a cycle, so the owner must exist
    first, then the club with owner_id set, then the memberships.
    """
    if owner.id is None:
        db_session.add(owner)
        db_session.flush()

    club.owner_id = owner.id
    db_session.add(club)
    if members:
        db_session.add_all(members)
    db_session.flush()

    for member in (owner,) + members:
        member.club_id = club.id
    db_session.commit()
    return club
