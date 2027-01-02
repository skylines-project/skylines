# -*- coding: utf-8 -*-

import os
from shutil import copyfile

import pytest

from skylines.model import Flight
from tests.data import add_fixtures, flights, igcs, users
from tests.frontend.views.helpers import html_error


@pytest.fixture
def sample_file(app, files_folder):
    path = os.path.join(app.config["SKYLINES_FILES_PATH"], "payload.bin")
    content = b"IGC\xff\x00-M\xc3\xbcller"
    with open(path, "wb") as handle:
        handle.write(content)
    return content


def test_files_returns_exact_bytes(client, sample_file):
    response = client.get("/files/payload.bin")
    assert response.status_code == 200
    assert response.data == sample_file
    assert response.headers["Content-Type"] == "application/octet-stream"


def test_files_missing_file(client, files_folder):
    response = client.get("/files/missing.bin")
    assert response.status_code == 404
    assert response.get_data(as_text=True) == html_error(
        404,
        "Not Found",
        "The requested URL was not found on the server. If you entered the "
        "URL manually please check your spelling and try again.",
    )


@pytest.mark.parametrize(
    "path",
    [
        "../secret_outside.txt",
        "..%2Fsecret_outside.txt",
        "%2e%2e%2fsecret_outside.txt",
    ],
)
def test_files_path_traversal_cannot_escape(app, client, files_folder, path):
    outside = os.path.join(
        os.path.dirname(app.config["SKYLINES_FILES_PATH"]), "secret_outside.txt"
    )
    with open(outside, "wb") as handle:
        handle.write(b"SECRET")
    try:
        response = client.get("/files/{0}".format(path))
        assert response.status_code == 404
        assert b"SECRET" not in response.data
        assert response.get_data(as_text=True) == html_error(
            404,
            "Not Found",
            "The requested URL was not found on the server. If you entered the "
            "URL manually please check your spelling and try again.",
        )
    finally:
        if os.path.exists(outside):
            os.remove(outside)


def _store_simple_igc(app):
    dest = os.path.join(app.config["SKYLINES_FILES_PATH"], "simple.igc")
    copyfile(igcs.simple_path, dest)
    with open(igcs.simple_path, "rb") as handle:
        return handle.read()


def test_public_igc_downloadable_anonymously(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PUBLIC,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    response = client.get("/files/simple.igc")
    assert response.status_code == 200
    assert response.data == content


def test_link_only_igc_downloadable_anonymously(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.LINK_ONLY,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    response = client.get("/files/simple.igc")
    assert response.status_code == 200
    assert response.data == content


def test_private_igc_denied_anonymously(app, client, db_session, files_folder):
    content = _store_simple_igc(app)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    response = client.get("/files/simple.igc")
    assert response.status_code == 404
    assert content not in response.data


@pytest.mark.parametrize("path", ["./simple.igc", "foo/../simple.igc"])
def test_private_igc_denied_via_alias_path(app, client, db_session, files_folder, path):
    content = _store_simple_igc(app)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    response = client.get("/files/{0}".format(path))
    assert response.status_code == 404
    assert content not in response.data
