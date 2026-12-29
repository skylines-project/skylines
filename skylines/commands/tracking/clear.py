from __future__ import print_function

import click
from skylines.database import db
from skylines.model import TrackingFix


class Clear(object):
    """ Clear all live tracks for a certain user """

    def run(self, user):
        result = TrackingFix.query(pilot_id=user).delete()
        db.session.commit()

        print("%d live tracks cleared." % result)


clear_command = click.Command(
    "clear",
    callback=Clear().run,
    help=Clear.__doc__,
    params=[
        click.Argument(["user"], type=int),
    ],
)
