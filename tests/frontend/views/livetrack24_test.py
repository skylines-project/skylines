# -*- coding: utf-8 -*-

from datetime import datetime

import pytest
from immobilus import immobilus

from skylines.model import TrackingFix, TrackingSession
from tests.data import add_fixtures, users
from tests.frontend.views.helpers import (
    client_php,
    html_error,
    registered_session_id,
    track,
)


@pytest.fixture
def pilot(db_session):
    user = users.test_user()
    user.tracking_delay = 2
    add_fixtures(db_session, user)
    return user


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_track_sessionless_fix_stores_values(client, pilot, method):
    tm = 1577836790  # 2019-12-31 23:59:50 UTC
    response = track(
        client,
        method,
        leolive=1,
        user=format(pilot.tracking_key, "X"),
        tm=tm,
        lat="50.5",
        lon="6.1",
        alt="1200",
        sog="90",
        cog="180",
    )

    assert response.status_code == 200
    assert response.get_data(as_text=True) == "OK"

    fix = TrackingFix.query().one()
    assert fix.pilot_id == pilot.id
    assert fix.time == datetime(2019, 12, 31, 23, 59, 50)
    assert fix.time_visible == datetime(2020, 1, 1, 0, 1, 50)
    assert fix.altitude == 1200
    assert fix.ground_speed == pytest.approx(90 / 3.6)
    assert fix.track == 180
    assert fix.location.latitude == pytest.approx(50.5)
    assert fix.location.longitude == pytest.approx(6.1)
    assert fix.ip == "127.0.0.1"
    assert TrackingSession.query().count() == 0


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_track_cog_360_normalized_to_zero(client, pilot, method):
    response = track(
        client,
        method,
        leolive=1,
        user=format(pilot.tracking_key, "X"),
        tm=1577836790,
        lat="50.5",
        lon="6.1",
        cog="360",
    )

    assert response.status_code == 200
    fix = TrackingFix.query().one()
    assert fix.track == 0


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_track_sessionless_fix_without_position(client, pilot, method):
    tm = 1577836790  # 2019-12-31 23:59:50 UTC
    response = track(
        client,
        method,
        leolive=1,
        user=format(pilot.tracking_key, "X"),
        tm=tm,
        alt="100",
    )

    assert response.status_code == 200
    assert response.get_data(as_text=True) == "OK"

    fix = TrackingFix.query().one()
    assert fix.pilot_id == pilot.id
    assert fix.time == datetime(2019, 12, 31, 23, 59, 50)
    assert fix.altitude == 100
    assert fix.location_wkt is None
    assert fix.elevation is None
    assert TrackingSession.query().count() == 0


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_track_session_fix_without_position(client, pilot, method):
    key = pilot.tracking_key
    sid = registered_session_id(key)
    create = track(client, method, leolive=2, user=format(key, "X"), sid=sid)
    assert create.status_code == 200

    response = track(client, method, leolive=4, sid=sid, tm=1577836800, alt="850")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "OK"

    fix = TrackingFix.query().one()
    assert fix.pilot_id == pilot.id
    assert fix.time == datetime(2020, 1, 1, 0, 0, 0)
    assert fix.altitude == 850
    assert fix.location_wkt is None
    assert fix.elevation is None


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_track_full_session_sequence(client, pilot, method):
    key = pilot.tracking_key
    sid = registered_session_id(key)

    create = track(
        client,
        method,
        leolive=2,
        user=format(key, "X"),
        sid=sid,
        client="XCSoar-Gerät",
        v="7.0-ä",
        phone="Nexus-Müll",
        gps="u-blox-ß",
        vname="Discus-2b-Über",
        vtype=1,
    )
    assert create.status_code == 200
    assert create.get_data(as_text=True) == "OK"

    session = TrackingSession.query().one()
    assert session.pilot_id == pilot.id
    assert session.lt24_id == sid
    assert session.ip_created == "127.0.0.1"
    assert session.client == "XCSoar-Gerät"
    assert session.client_version == "7.0-ä"
    assert session.device == "Nexus-Müll"
    assert session.gps_device == "u-blox-ß"
    assert session.aircraft_model == "Discus-2b-Über"
    assert session.aircraft_type == 1
    assert session.time_finished is None
    assert session.finish_status is None

    fix_response = track(
        client,
        method,
        leolive=4,
        sid=sid,
        tm=1577836800,
        lat="51.0",
        lon="7.0",
        alt="900",
        sog="36",
        cog="90",
    )
    assert fix_response.status_code == 200
    assert fix_response.get_data(as_text=True) == "OK"

    fix = TrackingFix.query().one()
    assert fix.pilot_id == pilot.id
    assert fix.time == datetime(2020, 1, 1, 0, 0, 0)
    assert fix.time_visible == datetime(2020, 1, 1, 0, 2, 0)
    assert fix.altitude == 900
    assert fix.ground_speed == pytest.approx(36 / 3.6)
    assert fix.track == 90
    assert fix.location.latitude == pytest.approx(51.0)
    assert fix.location.longitude == pytest.approx(7.0)

    with immobilus("2020-01-01 01:15:30"):
        finish = track(client, method, leolive=3, sid=sid, prid=2)

    assert finish.status_code == 200
    assert finish.get_data(as_text=True) == "OK"

    session = TrackingSession.query().one()
    assert session.time_finished == datetime(2020, 1, 1, 1, 15, 30)
    assert session.ip_finished == "127.0.0.1"
    assert session.finish_status == 2


def test_track_truncates_long_client_strings(client, pilot):
    key = pilot.tracking_key
    sid = registered_session_id(key)
    response = track(
        client,
        "POST",
        leolive=2,
        user=format(key, "X"),
        sid=sid,
        client="C" * 40 + "ä",
        v="V" * 20,
        phone="P" * 40 + "ü",
        gps="G" * 40,
        vname="Segelflugzeug-Müller-" + ("X" * 60),
        vtype=3,
    )
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "OK"

    session = TrackingSession.query().one()
    assert session.client == "C" * 32
    assert session.client_version == "V" * 8
    assert session.device == "P" * 32
    assert session.gps_device == "G" * 32
    assert session.aircraft_model == ("Segelflugzeug-Müller-" + ("X" * 60))[:64]
    assert len(session.aircraft_model) == 64
    assert session.aircraft_type == 3


def test_track_crosses_utc_midnight_with_frozen_clock(client, db_session):
    pilot = users.test_user()
    pilot.tracking_delay = 5
    add_fixtures(db_session, pilot)
    key = pilot.tracking_key
    sid = registered_session_id(key)

    with immobilus("2019-12-31 23:50:00"):
        create = track(
            client,
            "POST",
            leolive=2,
            user=format(key, "X"),
            sid=sid,
            client="Midnight",
        )
    assert create.status_code == 200
    assert create.get_data(as_text=True) == "OK"

    session = TrackingSession.query().one()
    assert session.time_created == datetime(2019, 12, 31, 23, 50, 0)

    before = track(
        client,
        "POST",
        leolive=4,
        sid=sid,
        tm=1577836790,  # 2019-12-31 23:59:50
        lat="50.0",
        lon="6.0",
        alt="1000",
    )
    assert before.status_code == 200
    assert before.get_data(as_text=True) == "OK"

    after = track(
        client,
        "POST",
        leolive=4,
        sid=sid,
        tm=1577836810,  # 2020-01-01 00:00:10
        lat="50.1",
        lon="6.1",
        alt="1100",
    )
    assert after.status_code == 200
    assert after.get_data(as_text=True) == "OK"

    fixes = TrackingFix.query().order_by(TrackingFix.time).all()
    assert len(fixes) == 2

    assert fixes[0].time == datetime(2019, 12, 31, 23, 59, 50)
    assert fixes[0].time_visible == datetime(2020, 1, 1, 0, 4, 50)
    assert fixes[0].altitude == 1000

    assert fixes[1].time == datetime(2020, 1, 1, 0, 0, 10)
    assert fixes[1].time_visible == datetime(2020, 1, 1, 0, 5, 10)
    assert fixes[1].altitude == 1100

    with immobilus("2020-01-01 00:30:00"):
        finish = track(client, "POST", leolive=3, sid=sid, prid=0)

    assert finish.status_code == 200
    assert finish.get_data(as_text=True) == "OK"

    session = TrackingSession.query().one()
    assert session.time_finished == datetime(2020, 1, 1, 0, 30, 0)
    assert session.finish_status == 0


@pytest.mark.parametrize(
    "params,status,name,description",
    [
        ({}, 400, "Bad Request", "`leolive` parameter is missing."),
        (
            {"leolive": 9},
            400,
            "Bad Request",
            "`leolive` must be an integer between 1 and 4.",
        ),
        (
            {"leolive": 1},
            400,
            "Bad Request",
            "`user` parameter is missing.",
        ),
        (
            {"leolive": 1, "user": "ZZZ"},
            400,
            "Bad Request",
            "`user` must be the hexadecimal tracking key.",
        ),
        (
            {"leolive": 1, "user": "DEAD"},
            404,
            "Not Found",
            "No pilot found with tracking key `DEAD`.",
        ),
        (
            {"leolive": 1, "user": "1E240"},
            400,
            "Bad Request",
            "`tm` (time) parameter is missing.",
        ),
        (
            {"leolive": 1, "user": "1E240", "tm": "abc", "lat": "1", "lon": "2"},
            400,
            "Bad Request",
            "`tm` (time) has to be a POSIX timestamp.",
        ),
        (
            {"leolive": 1, "user": "1E240", "tm": "1", "lat": "x", "lon": "2"},
            400,
            "Bad Request",
            "`lat` and `lon` have to be floating point value in degrees (WGS84).",
        ),
        (
            {
                "leolive": 1,
                "user": "1E240",
                "tm": "1",
                "lat": "1",
                "lon": "2",
                "alt": "x",
            },
            400,
            "Bad Request",
            "`alt` has to be an integer value in meters.",
        ),
        (
            {
                "leolive": 1,
                "user": "1E240",
                "tm": "1",
                "lat": "1",
                "lon": "2",
                "alt": "99999",
            },
            400,
            "Bad Request",
            "`alt` has to be a valid altitude in the range of -1000 to 15000 meters.",
        ),
        (
            {
                "leolive": 1,
                "user": "1E240",
                "tm": "1",
                "lat": "1",
                "lon": "2",
                "sog": "x",
            },
            400,
            "Bad Request",
            "`sog` (speed over ground) has to be an integer value in km/h.",
        ),
        (
            {
                "leolive": 1,
                "user": "1E240",
                "tm": "1",
                "lat": "1",
                "lon": "2",
                "sog": "999",
            },
            400,
            "Bad Request",
            "`sog` (speed over ground) has to be a valid speed in the range of 0 to 500 km/h.",
        ),
        (
            {
                "leolive": 1,
                "user": "1E240",
                "tm": "1",
                "lat": "1",
                "lon": "2",
                "cog": "x",
            },
            400,
            "Bad Request",
            "`cog` (course over ground) has to be an integer value in degrees.",
        ),
        (
            {
                "leolive": 1,
                "user": "1E240",
                "tm": "1",
                "lat": "1",
                "lon": "2",
                "cog": "361",
            },
            400,
            "Bad Request",
            "`cog` (course over ground) has to be a valid angle between 0 and 360 degrees.",
        ),
        (
            {"leolive": 2, "user": "DEAD"},
            404,
            "Not Found",
            "No pilot found with tracking key `DEAD`.",
        ),
        (
            {"leolive": 2, "user": "1E240"},
            400,
            "Bad Request",
            "`sid` parameter is missing.",
        ),
        (
            {"leolive": 2, "user": "1E240", "sid": "abc"},
            400,
            "Bad Request",
            "`sid` must be an integer.",
        ),
        (
            {"leolive": 3, "sid": 0x80000001},
            404,
            "Not Found",
            "No open tracking session found with id `2147483649`.",
        ),
        (
            {"leolive": 4, "sid": 0x80000001, "tm": "1", "lat": "1", "lon": "2"},
            404,
            "Not Found",
            "No open tracking session found with id `2147483649`.",
        ),
    ],
)
def test_track_rejections_store_nothing(
    client, pilot, params, status, name, description
):
    response = track(client, "GET", **params)
    assert response.status_code == status
    assert response.get_data(as_text=True) == html_error(status, name, description)
    assert TrackingFix.query().count() == 0
    assert TrackingSession.query().count() == 0


def test_track_huge_timestamp_is_bad_request(client, pilot):
    response = track(
        client,
        "GET",
        leolive=1,
        user=format(pilot.tracking_key, "X"),
        tm="99999999999999999999",
        lat="1",
        lon="2",
    )
    assert response.status_code == 400
    assert response.get_data(as_text=True) == html_error(
        400,
        "Bad Request",
        "`tm` (time) has to be a POSIX timestamp.",
    )
    assert TrackingFix.query().count() == 0
    assert TrackingSession.query().count() == 0


def test_track_session_id_must_match_tracking_key(client, pilot):
    key = pilot.tracking_key
    bad_sid = 0x80000000 | ((key + 1) & 0x00FFFFFF)
    response = track(
        client,
        "POST",
        leolive=2,
        user=format(key, "X"),
        sid=bad_sid,
    )
    assert response.status_code == 400
    assert response.get_data(as_text=True) == html_error(
        400,
        "Bad Request",
        "The right three bytes must match the userid (tracking key).",
    )
    assert TrackingSession.query().count() == 0
    assert TrackingFix.query().count() == 0


def test_track_invalid_vtype_stores_nothing(client, pilot):
    key = pilot.tracking_key
    response = track(
        client,
        "POST",
        leolive=2,
        user=format(key, "X"),
        sid=registered_session_id(key),
        vtype="x",
    )
    assert response.status_code == 400
    assert response.get_data(as_text=True) == html_error(
        400, "Bad Request", "`vtype` has to be a valid integer."
    )
    assert TrackingSession.query().count() == 0


@pytest.mark.parametrize("prid", ["x", "5", "-1"])
def test_track_invalid_prid_does_not_finish_session(client, pilot, db_session, prid):
    key = pilot.tracking_key
    sid = registered_session_id(key)
    assert (
        track(client, "POST", leolive=2, user=format(key, "X"), sid=sid).status_code
        == 200
    )

    response = track(client, "POST", leolive=3, sid=sid, prid=prid)
    assert response.status_code == 400
    assert response.get_data(as_text=True) == html_error(
        400, "Bad Request", "`prid` must be an integer between 0 and 4."
    )

    db_session.rollback()
    session = TrackingSession.query().one()
    assert session.time_finished is None
    assert session.ip_finished is None
    assert session.finish_status is None


def test_track_unregistered_session_id_is_not_implemented(client, pilot):
    response = track(
        client,
        "GET",
        leolive=2,
        user=format(pilot.tracking_key, "X"),
        sid=pilot.tracking_key & 0x00FFFFFF,
    )
    assert response.status_code == 501
    assert response.get_data(as_text=True) == (
        '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">\n'
        "<title>501 Not Implemented</title>\n"
        "<h1>Not Implemented</h1>\n"
        "<p>Unregistered users are not supported.</p>\n"
    )
    assert TrackingSession.query().count() == 0


def test_track_finished_session_rejects_further_fixes(client, pilot):
    key = pilot.tracking_key
    sid = registered_session_id(key)
    assert (
        track(client, "POST", leolive=2, user=format(key, "X"), sid=sid).status_code
        == 200
    )
    with immobilus("2020-01-01 12:00:00"):
        assert track(client, "POST", leolive=3, sid=sid).status_code == 200

    response = track(
        client,
        "POST",
        leolive=4,
        sid=sid,
        tm=1577836900,
        lat="1",
        lon="2",
    )
    assert response.status_code == 404
    assert response.get_data(as_text=True) == html_error(
        404,
        "Not Found",
        "No open tracking session found with id `{0}`.".format(sid),
    )
    assert TrackingFix.query().count() == 0


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_client_php_known_and_unknown_keys(client, pilot, method):
    known = client_php(client, method, op="login", user=format(pilot.tracking_key, "X"))
    assert known.status_code == 200
    assert known.get_data(as_text=True) == "{0:d}".format(pilot.tracking_key)

    unknown = client_php(client, method, op="login", user="DEADBEEF")
    assert unknown.status_code == 200
    assert unknown.get_data(as_text=True) == "0"


@pytest.mark.parametrize(
    "params,description",
    [
        ({}, "`op` parameter is missing."),
        ({"op": "logout"}, "`op` parameter has to be `login`."),
        ({"op": "login"}, "`user` parameter is missing."),
        (
            {"op": "login", "user": "ZZZ"},
            "`user` must be the hexadecimal tracking key.",
        ),
    ],
)
def test_client_php_bad_requests(client, params, description):
    response = client_php(client, "GET", **params)
    assert response.status_code == 400
    assert response.get_data(as_text=True) == html_error(
        400, "Bad Request", description
    )
