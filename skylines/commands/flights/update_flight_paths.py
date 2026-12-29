from __future__ import print_function

import click

from sqlalchemy.orm import joinedload
from skylines.database import db
from skylines.model import Flight

from .selector import selector_options, select


class UpdateFlightPaths(object):
    """ Update Skylines flight paths """

    def run(self, force, **kwargs):
        q = db.session.query(Flight)
        q = q.options(joinedload(Flight.igc_file))
        q = q.order_by(Flight.id)

        q = select(q, **kwargs)

        if not q:
            quit()

        if not force:
            q = q.filter(Flight.needs_analysis == True)

        self.incremental(self.do, q)

    def do(self, flight):
        print(flight.id)
        return flight.update_flight_path()

    def apply_and_commit(self, func, q):
        n_success, n_failed = 0, 0
        for record in q:
            if func(record):
                n_success += 1
            else:
                n_failed += 1
        if n_success > 0:
            print("commit")
            db.session.commit()
        return n_success, n_failed

    def incremental(self, func, q):
        """Repeatedly query 10 records and invoke the callback, commit
        after each chunk."""
        n = 10
        offset = 0
        while True:
            n_success, n_failed = self.apply_and_commit(func, q.offset(offset).limit(n))
            if n_success == 0 and n_failed == 0:
                break
            offset += n_failed + n_success


update_flight_paths_command = click.Command(
    "update-flight-paths",
    callback=UpdateFlightPaths().run,
    help=UpdateFlightPaths.__doc__,
    params=selector_options
    + [
        click.Option(
            ["--force"],
            is_flag=True,
            help="re-analyse all flights, not just the scheduled ones",
        ),
    ],
)
