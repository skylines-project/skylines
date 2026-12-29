import code

import click

from flask import current_app
from skylines import model, database


def make_context():
    return dict(app=current_app, model=model, db=database.db)


@click.command("shell")
def shell_command():
    """Runs a Python shell inside Flask application context."""
    code.interact(local=make_context())
