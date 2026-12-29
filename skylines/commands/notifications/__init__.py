import click

from .mark_all_unread import mark_all_unread_command

manager = click.Group(help="Perform operations related to notifications")
manager.add_command(mark_all_unread_command)
