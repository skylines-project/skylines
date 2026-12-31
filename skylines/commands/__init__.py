import sys

import click
from flask.cli import ScriptInfo
from flask_migrate import Migrate
from flask_migrate.cli import db as migrate_group

from .shell import shell_command
from .server import runserver_command

from .aircraft import manager as aircraft_manager
from .celery import manager as celery_manager
from .cleanup import manager as cleanup_manager
from .database import manager as database_manager
from .flights import manager as flights_manager
from .import_ import manager as import_manager
from .notifications import manager as notifications_manager
from .tracking import manager as tracking_manager
from .users import manager as users_manager

from .search import search_command

from skylines.app import create_app
from skylines.database import db
from config import to_envvar


def _create_app(config):
    if not to_envvar(config):
        print('Config file "{}" not found.'.format(config))
        sys.exit(1)

    app = create_app()
    app.migrate = Migrate(app, db)
    return app


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("-c", "--config", help="Path to a configuration file")
@click.pass_context
def manager(ctx, config):
    app = _create_app(config)
    app_context = app.app_context()
    app_context.push()
    ctx.call_on_close(app_context.pop)
    # flask-migrate's commands look up the app through a ScriptInfo object
    ctx.obj = ScriptInfo(create_app=lambda: app, set_debug_flag=False)


manager.add_command(shell_command)
manager.add_command(runserver_command)
manager.add_command(migrate_group, "migrate")

manager.add_command(aircraft_manager, "aircraft")
manager.add_command(celery_manager, "celery")
manager.add_command(cleanup_manager, "cleanup")
manager.add_command(database_manager, "db")
manager.add_command(flights_manager, "flights")
manager.add_command(import_manager, "import")
manager.add_command(notifications_manager, "notifications")
manager.add_command(tracking_manager, "tracking")
manager.add_command(users_manager, "users")

manager.add_command(search_command)
