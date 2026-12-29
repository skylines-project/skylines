from __future__ import print_function

import click

import os
import shutil
from flask import current_app
from skylines.database import db
from skylines.model import Flight, IGCFile

from .selector import selector_options, select


class CopyFlights(object):
    """ Copy flight files by one or more properties """

    def run(self, dest, **kwargs):
        if not os.path.exists(dest):
            print("Creating destination directory: " + dest)
            os.makedirs(dest)

        query = (
            db.session.query(Flight)
            .join(Flight.takeoff_airport)
            .join(IGCFile)
            .order_by(Flight.id)
        )

        query = select(query, **kwargs)

        if not query:
            quit()

        for flight in query:
            print("Flight: " + str(flight.id) + " " + flight.igc_file.filename)
            src = os.path.join(
                current_app.config["SKYLINES_FILES_PATH"], flight.igc_file.filename
            )
            shutil.copy(src, dest)


copy_flights_command = click.Command(
    "copy-flights",
    callback=CopyFlights().run,
    help=CopyFlights.__doc__,
    params=[
        click.Argument(["dest"]),
    ]
    + selector_options,
)
