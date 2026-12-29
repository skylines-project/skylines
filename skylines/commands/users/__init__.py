import click

from .merge import merge_command
from .email import email_command

manager = click.Group(help="Perform operations related to user accounts")
manager.add_command(email_command)
manager.add_command(merge_command)
