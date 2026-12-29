import click
from skylines.database import db
from skylines.model import User


class FillMissingKeys(object):
    """ Generate tracking keys for user accounts that don't have one. """

    def run(self):
        keyless_users = User.query(tracking_key=None)

        for i, user in enumerate(keyless_users):
            user.generate_tracking_key()

            if i % 25 == 0:
                db.session.flush()

        db.session.commit()


fill_missing_keys_command = click.Command(
    "fill-missing-keys",
    callback=FillMissingKeys().run,
    help=FillMissingKeys.__doc__,
)
