import click

from .clear import clear_command
from .delete_old import delete_old_command
from .export import export_command
from .fill_missing_keys import fill_missing_keys_command
from .generate import generate_command
from .generate_through_daemon import generate_through_daemon_command
from .server import server_command
from .stats import stats_command

manager = click.Group(help="Perform operations related to live tracking")
manager.add_command(clear_command)
manager.add_command(delete_old_command)
manager.add_command(export_command)
manager.add_command(fill_missing_keys_command)
manager.add_command(generate_command)
manager.add_command(generate_through_daemon_command)
manager.add_command(server_command)
manager.add_command(stats_command)
