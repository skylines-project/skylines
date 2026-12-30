"""Shared helpers for Celery background-job tests.

Call task.run(...) rather than apply(). Production uses ContextTask so a
worker process always has the right Flask app; in this suite create_api_app()
may have bound ContextTask to a different app with its own SKYLINES_FILES_PATH,
and apply() would then miss files the test copied for the current app.
"""
from __future__ import absolute_import

from shutil import copyfile

import pytest

from skylines.lib import files
from tests.data import flights, igcs, users


@pytest.fixture
def john(db_session):
    user = users.john()
    db_session.add(user)
    db_session.flush()
    return user


def copy_igc(filename, source_path):
    copyfile(source_path, files.filename_to_path(filename))


def add_recorded_flight(
    db_session, owner, source_path, filename, md5, igc_kwargs=None, **flight_kwargs
):
    """Create a Flight whose IGC bytes are present under SKYLINES_FILES_PATH."""
    kwargs = dict(filename=filename, md5=md5)
    if igc_kwargs:
        kwargs.update(igc_kwargs)
    igc_file = igcs.simple(owner, **kwargs)
    db_session.add(igc_file)

    flight = flights.one(igc_file, **flight_kwargs)
    db_session.add(flight)
    copy_igc(filename, source_path)
    db_session.flush()
    return flight
