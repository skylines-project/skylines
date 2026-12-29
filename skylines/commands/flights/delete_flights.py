from __future__ import print_function

import click

from skylines.database import db
from skylines.model import Flight, IGCFile
from skylines.lib import files

from .selector import selector_options, select


class DeleteFlights(object):
    """ Delete flights by given criteria """

    def run(self, confirm, **kwargs):

        query = (
            db.session.query(Flight)
            .outerjoin(Flight.takeoff_airport)
            .join(IGCFile)
            .order_by(Flight.id)
        )

        query = select(query, **kwargs)

        if not query:
            quit()

        for flight in query:
            print("Flight: " + str(flight.id) + " " + flight.igc_file.filename)

            if confirm:
                files.delete_file(flight.igc_file.filename)
                db.session.delete(flight)
                db.session.delete(flight.igc_file)
                db.session.commit()


delete_flights_command = click.Command(
    "delete-flights",
    callback=DeleteFlights().run,
    help=DeleteFlights.__doc__,
    params=selector_options
    + [
        click.Option(
            ["--confirm"],
            is_flag=True,
            help="confirm to really delete the selected flights",
        ),
    ],
)
