from __future__ import print_function

import click

import sys

from skylines.database import db
from skylines.model import User, Club, IGCFile, Flight, TrackingFix


class Merge(object):
    """ Merge two user accounts """

    def run(self, new_id, old_id):
        new = db.session.query(User).get(new_id)
        if not new:
            print("No such user: %d" % new_id, file=sys.stderr)
            sys.exit(1)

        old = db.session.query(User).get(old_id)
        if not old:
            print("No such user: %d" % old_id, file=sys.stderr)
            sys.exit(1)

        if old.club != new.club:
            print("Different club;", old.club, new.club, file=sys.stderr)
            sys.exit(1)

        db.session.query(Club).filter_by(owner_id=old_id).update({"owner_id": new_id})
        db.session.query(IGCFile).filter_by(owner_id=old_id).update(
            {"owner_id": new_id}
        )
        db.session.query(Flight).filter_by(pilot_id=old_id).update({"pilot_id": new_id})
        db.session.query(Flight).filter_by(co_pilot_id=old_id).update(
            {"co_pilot_id": new_id}
        )
        db.session.query(TrackingFix).filter_by(pilot_id=old_id).update(
            {"pilot_id": new_id}
        )
        db.session.flush()
        db.session.commit()

        new = db.session.query(User).get(new_id)
        old = db.session.query(User).get(old_id)
        assert new and old

        db.session.delete(old)
        db.session.flush()

        if new.email_address is None and old.email_address is not None:
            new.email_address = old.email_address

        if new._password is None and old._password is not None:
            new._password = old._password

        # TODO: merge display name or not?

        if old.tracking_key is not None:
            new.tracking_key = old.tracking_key

        db.session.commit()


merge_command = click.Command(
    "merge",
    callback=Merge().run,
    help=Merge.__doc__,
    params=[
        click.Argument(["new_id"], type=int),
        click.Argument(["old_id"], type=int),
    ],
)
