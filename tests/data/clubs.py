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


def commit_owner_member(db_session, club, owner, *extra):
    """Persist a club whose owner is also a member.

    Club.owner_id and User.club_id form a cycle, so the owner must exist
    first, then the club with owner_id set, then the membership.
    """
    if owner.id is None:
        db_session.add(owner)
        db_session.flush()

    club.owner_id = owner.id
    db_session.add(club)
    if extra:
        db_session.add_all(extra)
    db_session.flush()

    owner.club_id = club.id
    db_session.commit()
    return club
