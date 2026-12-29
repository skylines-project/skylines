import click
from skylines.database import db
from skylines.model import Notification


class MarkAllUnread(object):
    """ Mark all notifications as unread """

    def run(self):
        Notification.query().update(dict(time_read=None))
        db.session.commit()


mark_all_unread_command = click.Command(
    "mark-all-unread",
    callback=MarkAllUnread().run,
    help=MarkAllUnread.__doc__,
)
