import click

from .analysis import analyze_command, analyze_delayed_command
from .copy_flights import copy_flights_command
from .delete_flights import delete_flights_command
from .update_flight_paths import update_flight_paths_command
from .find_meetings import find_meetings_command

manager = click.Group(help="Perform operations related to recorded flights")
manager.add_command(analyze_command)
manager.add_command(analyze_delayed_command)
manager.add_command(copy_flights_command)
manager.add_command(delete_flights_command)
manager.add_command(update_flight_paths_command)
manager.add_command(find_meetings_command)
