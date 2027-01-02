# -*- coding: utf-8 -*-

import os
from shutil import copyfile

from skylines.model import Flight
from tests.api import auth_for
from tests.data import add_fixtures, flights, igcs, users


def _store_simple_igc(app):
    dest = os.path.join(app.config["SKYLINES_FILES_PATH"], "simple.igc")
    copyfile(igcs.simple_path, dest)
    with open(igcs.simple_path, "rb") as handle:
        return handle.read()


def test_owner_can_download_private_igc(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    john = users.john()
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=john),
    )
    add_fixtures(db_session, flight, john)

    res = client.get("/flights/{id}/igc".format(id=flight.id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.data == content


def test_unauthenticated_private_igc_denied(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}/igc".format(id=flight.id))
    assert res.status_code == 404
    assert content not in res.data


def test_stranger_private_igc_denied(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    jane = users.jane()
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight, jane)

    res = client.get("/flights/{id}/igc".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 404
    assert content not in res.data


def test_public_igc_downloadable_anonymously(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PUBLIC,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}/igc".format(id=flight.id))
    assert res.status_code == 200
    assert res.data == content
