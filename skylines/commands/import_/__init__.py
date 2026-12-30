import click

from .airspace import airspace_command
from .cup import cup_command
from .dmst_index import dmst_index_command
from .mwp import mwp_command
from .welt2000 import welt2000_command

manager = click.Group(help="Import external data into the database")
manager.add_command(airspace_command)
manager.add_command(cup_command)
manager.add_command(dmst_index_command)
manager.add_command(mwp_command)
manager.add_command(welt2000_command)
