# -*- coding: utf-8 -*-
from __future__ import absolute_import

import pytest

try:
    from unittest.mock import Mock, patch
except ImportError:
    from mock import Mock, patch
from immobilus import immobilus

from skylines.database import db
from skylines.model import TrackingFix, User, Follower, Club

import struct
from skylines.tracking import server as _server
from skylines.tracking.crc import set_crc, check_crc
from datetime import datetime, timedelta
from sqlalchemy.exc import SQLAlchemyError

HOST_PORT = ("127.0.0.1", 5597)

# Hardcoded expected replies (CRC precomputed). Recomputing with set_crc
# in the assertion would not catch a broken crc helper.
EXPECTED_ACK_BAD_KEY = (
    b"\x5d\xf4\xb6\x7b\x10\x49\x00\x02\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x2a\x00\x00\x00\x00\x00\x01"
)
EXPECTED_ACK_PING_ID_7 = (
    b"\x5d\xf4\xb6\x7b\x84\x94\x00\x02\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x07\x00\x00\x00\x00\x00\x00"
)
EXPECTED_USER_NAME_NOT_FOUND = (
    b"\x5d\xf4\xb6\x7b\xd0\xd4\x00\x07\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x0f\x42\x3f\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00"
)
EXPECTED_USER_NAME_UTF8 = (
    b"\x5d\xf4\xb6\x7b\x62\x8f\x00\x07\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x0a\x00\x00\x00\x00\x00\x00\x00\x05\x0f\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x4a\xc3\xbc\x72\x67\x65\x6e\x20"
    b"\x4d\xc3\xbc\x6c\x6c\x65\x72"
)
EXPECTED_USER_NAME_TRUNCATED = (
    b"\x5d\xf4\xb6\x7b\x71\x27\x00\x07\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x0b\x00\x00\x00\x00\x00\x00\x00\x00\x80\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00" + (b"\xc3\x84" * 64)
)
# One fix at 11:55:00.250 (milliseconds included in the packed time field).
EXPECTED_TRAFFIC_ONE_FIX = (
    b"\x5d\xf4\xb6\x7b\x07\xe0\x00\x05\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x14\x02\x8e\x9b\x1a"
    b"\x03\x21\x16\x20\x00\x72\x70\xe0\x04\xd2\x00\x00\x00\x00\x00\x00"
)
# Same fix geometry at 23:50:00.250, returned after UTC midnight.
EXPECTED_TRAFFIC_ACROSS_MIDNIGHT = (
    b"\x5d\xf4\xb6\x7b\x80\x24\x00\x05\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x14\x05\x1d\x35\x3a"
    b"\x03\x21\x16\x20\x00\x72\x70\xe0\x04\xd2\x00\x00\x00\x00\x00\x00"
)


@pytest.fixture(scope="function")
def server(app, db_session):
    _server.TrackingServer.__init__ = Mock(return_value=None)
    server = _server.TrackingServer()
    server.app = app
    yield server
    TrackingFix.query().delete()


def test_ping(server):
    """ Tracking server sends ACK when PING is received """

    # Create fake ping message
    ping_id = 42
    message = struct.pack(
        "!IHHQHHI", _server.MAGIC, 0, _server.TYPE_PING, 0, ping_id, 0, 0
    )
    message = set_crc(message)

    # Create mockup function
    def check_pong(data, host_port):
        # Make sure the host and port match up
        assert host_port == HOST_PORT

        # Check if this is a valid message
        assert len(data) >= 16

        header = struct.unpack("!IHHQ", data[:16])
        assert header[0] == _server.MAGIC
        assert check_crc(data)

        assert header[2] == _server.TYPE_ACK

        ping_id2, _, flags = struct.unpack("!HHI", data[16:])
        assert ping_id2 == ping_id
        assert flags & _server.FLAG_ACK_BAD_KEY

    # Connect mockup function to tracking server
    server.socket = Mock()
    server.socket.sendto = Mock(side_effect=check_pong)

    # Send fake ping message
    server.handle(message, HOST_PORT)

    # Check that mockup function was called
    assert server.socket.sendto.called


def test_ping_with_key(server, test_user):
    """ Tracking server can query by tracking key """

    # Create fake ping message
    ping_id = 42
    message = struct.pack(
        "!IHHQHHI",
        _server.MAGIC,
        0,
        _server.TYPE_PING,
        test_user.tracking_key,
        ping_id,
        0,
        0,
    )
    message = set_crc(message)

    # Create mockup function
    def check_pong(data, host_port):
        # Make sure the host and port match up
        assert host_port == HOST_PORT

        # Check if this is a valid message
        assert len(data) >= 16

        header = struct.unpack("!IHHQ", data[:16])
        assert header[0] == _server.MAGIC
        assert check_crc(data)

        assert header[2] == _server.TYPE_ACK

        ping_id2, _, flags = struct.unpack("!HHI", data[16:])
        assert ping_id2 == ping_id
        assert not (flags & _server.FLAG_ACK_BAD_KEY)

    # Connect mockup function to tracking server
    server.socket = Mock()
    server.socket.sendto = Mock(side_effect=check_pong)

    # Send fake ping message
    server.handle(message, HOST_PORT)

    # Check that mockup function was called
    assert server.socket.sendto.called


def create_fix_message(
    tracking_key,
    time,
    latitude=None,
    longitude=None,
    track=None,
    ground_speed=None,
    airspeed=None,
    altitude=None,
    vario=None,
    enl=None,
):

    flags = 0

    if latitude is None or longitude is None:
        latitude = 0
        longitude = 0
    else:
        latitude *= 1000000
        longitude *= 1000000
        flags |= _server.FLAG_LOCATION

    if track is None:
        track = 0
    else:
        flags |= _server.FLAG_TRACK

    if ground_speed is None:
        ground_speed = 0
    else:
        ground_speed *= 16
        flags |= _server.FLAG_GROUND_SPEED

    if airspeed is None:
        airspeed = 0
    else:
        airspeed *= 16
        flags |= _server.FLAG_AIRSPEED

    if altitude is None:
        altitude = 0
    else:
        flags |= _server.FLAG_ALTITUDE

    if vario is None:
        vario = 0
    else:
        vario *= 256
        flags |= _server.FLAG_VARIO

    if enl is None:
        enl = 0
    else:
        flags |= _server.FLAG_ENL

    message = struct.pack(
        "!IHHQIIiiIHHHhhH",
        _server.MAGIC,
        0,
        _server.TYPE_FIX,
        tracking_key,
        flags,
        int(time),
        int(latitude),
        int(longitude),
        0,
        int(track),
        int(ground_speed),
        int(airspeed),
        int(altitude),
        int(vario),
        int(enl),
    )

    return set_crc(message)


def test_empty_tracking_key(server):
    """ Tracking server declines fixes without tracking key """

    # Create fake fix message
    message = create_fix_message(0, 0)

    # Send fake ping message
    server.handle(message, HOST_PORT)

    # Check if the message was properly received
    assert TrackingFix.query().count() == 0


def test_empty_fix(server, test_user):
    """ Tracking server accepts empty fixes """

    # Create fake fix message
    message = create_fix_message(test_user.tracking_key, 0)

    utcnow_return_value = datetime(year=2005, month=4, day=13)
    with patch("skylines.tracking.server.datetime") as datetime_mock:
        datetime_mock.combine.side_effect = lambda *args, **kw: datetime.combine(
            *args, **kw
        )

        # Connect utcnow mockup
        datetime_mock.utcnow.return_value = utcnow_return_value

        # Send fake ping message
        server.handle(message, HOST_PORT)

    # Check if the message was properly received and written to the database
    fixes = TrackingFix.query().all()

    assert len(fixes) == 1

    fix = fixes[0]
    assert fix.ip == HOST_PORT[0]

    assert fix.time == utcnow_return_value
    assert fix.location_wkt is None
    assert fix.track is None
    assert fix.ground_speed is None
    assert fix.airspeed is None
    assert fix.altitude is None
    assert fix.vario is None
    assert fix.engine_noise_level is None


def test_real_fix(server, test_user):
    """ Tracking server accepts real fixes """

    utcnow_return_value = datetime(
        year=2013, month=1, day=1, hour=12, minute=34, second=56
    )

    # Create fake fix message
    now = utcnow_return_value
    now_s = ((now.hour * 60) + now.minute) * 60 + now.second
    message = create_fix_message(
        test_user.tracking_key,
        now_s * 1000,
        latitude=52.7,
        longitude=7.52,
        track=234,
        ground_speed=33.25,
        airspeed=32.0,
        altitude=1234,
        vario=2.25,
        enl=10,
    )

    with patch("skylines.tracking.server.datetime") as datetime_mock:
        datetime_mock.combine.side_effect = lambda *args, **kw: datetime.combine(
            *args, **kw
        )

        # Connect utcnow mockup
        datetime_mock.utcnow.return_value = utcnow_return_value

        # Send fake ping message
        server.handle(message, HOST_PORT)

    # Check if the message was properly received and written to the database
    fixes = TrackingFix.query().all()

    assert len(fixes) == 1

    fix = fixes[0]
    assert fix.ip == HOST_PORT[0]

    assert fix.time == utcnow_return_value
    assert fix.time_visible == utcnow_return_value + timedelta(minutes=2)
    assert fix.location.to_wkt() == "POINT(7.52 52.7)"
    assert fix.track == 234
    assert fix.ground_speed == 33.25
    assert fix.airspeed == 32.0
    assert fix.altitude == 1234
    assert fix.vario == 2.25
    assert fix.engine_noise_level == 10


def test_failing_fix(server, test_user):
    """ Tracking server handles SQLAlchemyError gracefully """

    now = datetime.utcnow()
    now_s = ((now.hour * 60) + now.minute) * 60 + now.second

    # Mock the transaction commit to fail
    commitmock = Mock(side_effect=SQLAlchemyError())
    with patch.object(db.session, "commit", commitmock):
        # Create fake fix message
        message = create_fix_message(test_user.tracking_key, now_s * 1000)

        # Send fake ping message
        server.handle(message, HOST_PORT)

    # Check if the message was properly received
    assert TrackingFix.query().count() == 0
    assert commitmock.called


# --- Midnight rollover tests ---


@pytest.mark.parametrize(
    "now_dt,fix_time_s,expected_dt",
    [
        # Forward rollover: server at 00:05, fix at 23:50 (late/queued packets)
        (
            datetime(2024, 6, 15, 0, 5, 0),
            23 * 3600 + 50 * 60,
            datetime(2024, 6, 14, 23, 50, 0),
        ),
        # Reverse rollover: server at 23:59, fix at 00:01 (ahead client clocks)
        (
            datetime(2024, 6, 15, 23, 59, 0),
            0 * 3600 + 1 * 60,
            datetime(2024, 6, 16, 0, 1, 0),
        ),
        # Same-day: server at 12:00, fix at 11:45
        (
            datetime(2024, 6, 15, 12, 0, 0),
            11 * 3600 + 45 * 60,
            datetime(2024, 6, 15, 11, 45, 0),
        ),
    ],
    ids=["forward_rollover", "reverse_rollover", "same_day"],
)
def test_midnight_rollover(server, test_user, now_dt, fix_time_s, expected_dt):
    """Fix timestamps roll over correctly around midnight"""
    message = create_fix_message(
        test_user.tracking_key,
        fix_time_s * 1000,
        latitude=52.0,
        longitude=7.0,
    )

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now_dt
        server.handle(message, HOST_PORT)

    fix = TrackingFix.query().one()
    assert fix.time == expected_dt


def test_bad_timestamp_uses_server_time(server, test_user):
    """Timestamps outside the acceptance window fall back to server time"""
    now_dt = datetime(2024, 6, 15, 12, 0, 0)
    # 6 hours behind -- well outside [-1800s, +180s]
    fix_time_s = 6 * 3600

    message = create_fix_message(
        test_user.tracking_key,
        fix_time_s * 1000,
        latitude=52.0,
        longitude=7.0,
    )

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now_dt
        server.handle(message, HOST_PORT)

    fix = TrackingFix.query().one()
    assert fix.time == now_dt


def test_future_timestamp_beyond_window_uses_server_time(server, test_user):
    """Timestamps > +180s in the future fall back to server time"""
    now_dt = datetime(2024, 6, 15, 12, 0, 0)
    # 5 minutes (300s) ahead -- outside the +180s future cap
    fix_time_s = 12 * 3600 + 5 * 60

    message = create_fix_message(
        test_user.tracking_key,
        fix_time_s * 1000,
        latitude=52.0,
        longitude=7.0,
    )

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now_dt
        server.handle(message, HOST_PORT)

    fix = TrackingFix.query().one()
    assert fix.time == now_dt


# --- TRAFFIC_REQUEST club-less tests ---


def test_traffic_request_club_only_without_club_sends_no_reply(server, db_session):
    """CLUB-only request from a pilot without a club sends no reply"""
    requester = create_pilot(
        db_session, user_id=10, tracking_key=0x1111, first_name=u"Req"
    )
    other = create_pilot(db_session, user_id=20, tracking_key=0x2222, first_name=u"Oth")
    _add_fix(db_session, other, datetime.utcnow() - timedelta(minutes=5))

    message = create_traffic_request_message(
        requester.tracking_key, _server.TRAFFIC_FLAG_CLUB
    )
    replies = capture_replies(server)
    server.handle(message, HOST_PORT)

    assert replies == []


def test_traffic_request_followees_and_club_without_club_only_followees(
    server, db_session
):
    """FOLLOWEES|CLUB from a club-less pilot returns only followed fixes"""
    requester = create_pilot(
        db_session, user_id=10, tracking_key=0x1111, first_name=u"Req"
    )
    followee = create_pilot(
        db_session, user_id=20, tracking_key=0x2222, first_name=u"Fol"
    )
    stranger = create_pilot(
        db_session, user_id=30, tracking_key=0x3333, first_name=u"Str"
    )
    Follower.follow(requester, followee)
    db_session.commit()

    now = datetime.utcnow()
    _add_fix(db_session, followee, now - timedelta(minutes=5))
    _add_fix(db_session, stranger, now - timedelta(minutes=3))

    flags = _server.TRAFFIC_FLAG_FOLLOWEES | _server.TRAFFIC_FLAG_CLUB
    message = create_traffic_request_message(requester.tracking_key, flags)
    replies = capture_replies(server)
    server.handle(message, HOST_PORT)

    assert len(replies) == 1
    records = _traffic_records(replies[0])
    assert len(records) == 1
    assert records[0][0] == followee.id


# --- USER_NAME_REQUEST tests ---


def create_user_name_request_message(tracking_key, user_id):
    """Build a USER_NAME_REQUEST packet for a given user_id"""
    message = struct.pack(
        "!IHHQII",
        _server.MAGIC,
        0,
        _server.TYPE_USER_NAME_REQUEST,
        tracking_key,
        user_id,
        0,  # Reserved padding to match expected 8-byte payload
    )
    return set_crc(message)


def test_user_name_request_found(server, test_user):
    """USER_NAME_REQUEST returns user data when user exists"""
    test_user.first_name = u"Test"
    test_user.last_name = u"Pilot"
    db.session.commit()

    message = create_user_name_request_message(test_user.tracking_key, test_user.id)

    responses = []
    server.socket = Mock()
    server.socket.sendto = Mock(side_effect=lambda data, addr: responses.append(data))

    server.handle(message, HOST_PORT)

    assert len(responses) == 1
    response = responses[0]

    header = struct.unpack("!IHHQ", response[:16])
    assert header[0] == _server.MAGIC
    assert header[2] == _server.TYPE_USER_NAME_RESPONSE
    assert check_crc(response)


def test_user_name_request_not_found(server, test_user):
    """USER_NAME_REQUEST returns NOT_FOUND for nonexistent user"""
    message = create_user_name_request_message(test_user.tracking_key, 999999)

    responses = []
    server.socket = Mock()
    server.socket.sendto = Mock(side_effect=lambda data, addr: responses.append(data))

    server.handle(message, HOST_PORT)

    assert len(responses) == 1
    response = responses[0]

    header = struct.unpack("!IHHQ", response[:16])
    assert header[0] == _server.MAGIC
    assert header[2] == _server.TYPE_USER_NAME_RESPONSE
    assert check_crc(response)

    # Check USER_FLAG_NOT_FOUND is set in the flags field
    # Payload structure: user_id (I), flags (I), club_id (I), len/padding (4B), 2I
    payload = struct.unpack("!IIIBBBBII", response[16:48])
    flags = payload[1]
    assert flags & _server.USER_FLAG_NOT_FOUND


def capture_replies(server):
    """Attach a mock socket that records every sendto payload."""
    replies = []
    server.socket = Mock()
    server.socket.sendto = Mock(side_effect=lambda data, addr: replies.append(data))
    return replies


def create_pilot(
    db_session,
    user_id,
    tracking_key,
    first_name,
    last_name=None,
    club=None,
    tracking_delay=0,
    email=None,
):
    """Insert a pilot with a fixed primary key for hardcoded reply bytes."""
    pilot = User(
        first_name=first_name,
        last_name=last_name,
        email_address=email or (u"pilot%d@test.de" % user_id),
    )
    pilot.id = user_id
    pilot.tracking_key = tracking_key
    pilot.tracking_delay = tracking_delay
    pilot.password = pilot.original_password = u"test"
    if club is not None:
        pilot.club = club
    db_session.add(pilot)
    db_session.commit()
    return pilot


def create_traffic_request_message(tracking_key, flags):
    message = struct.pack(
        "!IHHQII",
        _server.MAGIC,
        0,
        _server.TYPE_TRAFFIC_REQUEST,
        tracking_key,
        flags,
        0,
    )
    return set_crc(message)


def create_header_message(msg_type, tracking_key, payload):
    """Build a CRC-valid packet with an arbitrary payload after the header."""
    message = struct.pack("!IHHQ", _server.MAGIC, 0, msg_type, tracking_key) + payload
    return set_crc(message)


def _add_fix(db_session, pilot, when, time_visible=None, altitude=1234):
    fix = TrackingFix(
        pilot=pilot,
        time=when,
        time_visible=when if time_visible is None else time_visible,
        altitude=altitude,
    )
    fix.set_location(7.5, 52.5)
    db_session.add(fix)
    db_session.commit()
    return fix


def _traffic_records(response):
    """Return [(pilot_id, time_ms, altitude), ...] from a TRAFFIC_RESPONSE."""
    _reserved0, _reserved1, count, _reserved2 = struct.unpack_from(
        "!HBBI", response, 16
    )
    records = []
    offset = 24
    for _ in range(count):
        pilot_id, time_ms, _lat, _lon, altitude, _r0, _r1 = struct.unpack_from(
            "!IIiihHI", response, offset
        )
        records.append((pilot_id, time_ms, altitude))
        offset += 24
    return records


def test_ping_exact_ack_bad_key_bytes(server):
    """PING with unknown key returns the exact ACK BAD_KEY packet bytes"""
    message = struct.pack("!IHHQHHI", _server.MAGIC, 0, _server.TYPE_PING, 0, 42, 0, 0)
    message = set_crc(message)

    replies = capture_replies(server)
    server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_ACK_BAD_KEY]


def test_ping_and_fix_non_ascii_pilot_name(server, db_session, capsys):
    """PING/FIX with a non-ASCII pilot name yield exact ACK bytes and a stored row"""
    pilot = create_pilot(
        db_session,
        user_id=10,
        tracking_key=0xABCDEF,
        first_name=u"Jürgen",
        last_name=u"Müller",
    )

    ping = struct.pack(
        "!IHHQHHI",
        _server.MAGIC,
        0,
        _server.TYPE_PING,
        pilot.tracking_key,
        7,
        0,
        0,
    )
    ping = set_crc(ping)

    replies = capture_replies(server)
    server.handle(ping, HOST_PORT)
    assert replies == [EXPECTED_ACK_PING_ID_7]
    assert capsys.readouterr()[0] == u"127.0.0.1 PING Jürgen Müller -> PONG\n"

    now = datetime(2013, 1, 1, 12, 34, 56)
    now_s = ((now.hour * 60) + now.minute) * 60 + now.second
    fix_msg = create_fix_message(
        pilot.tracking_key,
        now_s * 1000,
        latitude=52.7,
        longitude=7.52,
        altitude=1000,
    )

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now
        server.handle(fix_msg, HOST_PORT)

    assert (
        capsys.readouterr()[0]
        == u"127.0.0.1 FIX Jürgen Müller 12:34:56 POINT(7.52 52.7)\n"
    )

    fix = TrackingFix.query().one()
    assert fix.pilot_id == pilot.id
    assert fix.ip == HOST_PORT[0]
    assert fix.time == now
    assert fix.altitude == 1000
    assert fix.location.to_wkt() == "POINT(7.52 52.7)"


def test_user_name_request_utf8_exact_bytes(server, db_session):
    """USER_NAME_RESPONSE carries the UTF-8 name and length as exact bytes"""
    club = Club(name=u"Test Club")
    club.id = 5
    db_session.add(club)
    db_session.commit()

    requester = create_pilot(
        db_session, user_id=9, tracking_key=111, first_name=u"Req", last_name=u"Uester"
    )
    create_pilot(
        db_session,
        user_id=10,
        tracking_key=222,
        first_name=u"Jürgen",
        last_name=u"Müller",
        club=club,
    )

    message = create_user_name_request_message(requester.tracking_key, 10)
    replies = capture_replies(server)
    server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_USER_NAME_UTF8]


def test_user_name_request_truncates_to_64_chars(server, db_session):
    """USER_NAME_RESPONSE truncates the unicode name to 64 characters before UTF-8"""
    requester = create_pilot(
        db_session, user_id=9, tracking_key=111, first_name=u"Req", last_name=u"Uester"
    )
    create_pilot(
        db_session,
        user_id=11,
        tracking_key=222,
        first_name=u"Ä" * 70,
        last_name=None,
    )

    message = create_user_name_request_message(requester.tracking_key, 11)
    replies = capture_replies(server)
    server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_USER_NAME_TRUNCATED]


def test_user_name_request_not_found_exact_bytes(server, test_user):
    """USER_NAME_RESPONSE NOT_FOUND matches the exact packet bytes"""
    message = create_user_name_request_message(test_user.tracking_key, 999999)
    replies = capture_replies(server)
    server.handle(message, HOST_PORT)
    assert replies == [EXPECTED_USER_NAME_NOT_FOUND]


def test_traffic_request_followees_exact_bytes(server, db_session):
    """TRAFFIC_REQUEST with FOLLOWEES returns the exact TRAFFIC_RESPONSE bytes"""
    now = datetime(2024, 6, 15, 12, 0, 0)
    fix_time = datetime(2024, 6, 15, 11, 55, 0, 250000)

    requester = create_pilot(
        db_session, user_id=10, tracking_key=0x1111, first_name=u"Req"
    )
    followee = create_pilot(
        db_session, user_id=20, tracking_key=0x2222, first_name=u"Fol"
    )
    Follower.follow(requester, followee)
    db_session.commit()
    _add_fix(db_session, followee, fix_time)

    message = create_traffic_request_message(
        requester.tracking_key, _server.TRAFFIC_FLAG_FOLLOWEES
    )
    replies = capture_replies(server)

    with immobilus(now):
        server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_TRAFFIC_ONE_FIX]


def test_traffic_request_club_exact_bytes(server, db_session):
    """TRAFFIC_REQUEST with CLUB returns the same latest club-mate fix bytes"""
    now = datetime(2024, 6, 15, 12, 0, 0)
    fix_time = datetime(2024, 6, 15, 11, 55, 0, 250000)

    club = Club(name=u"Club")
    club.id = 3
    db_session.add(club)
    db_session.commit()

    requester = create_pilot(
        db_session,
        user_id=10,
        tracking_key=0x1111,
        first_name=u"Req",
        club=club,
    )
    mate = create_pilot(
        db_session,
        user_id=20,
        tracking_key=0x2222,
        first_name=u"Mate",
        club=club,
    )
    _add_fix(db_session, mate, fix_time)

    message = create_traffic_request_message(
        requester.tracking_key, _server.TRAFFIC_FLAG_CLUB
    )
    replies = capture_replies(server)

    with immobilus(now):
        server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_TRAFFIC_ONE_FIX]


def test_traffic_request_both_flags_exact_bytes(server, db_session):
    """TRAFFIC_REQUEST with FOLLOWEES|CLUB still returns one deduped fix"""
    now = datetime(2024, 6, 15, 12, 0, 0)
    fix_time = datetime(2024, 6, 15, 11, 55, 0, 250000)

    club = Club(name=u"Club")
    club.id = 3
    db_session.add(club)
    db_session.commit()

    requester = create_pilot(
        db_session,
        user_id=10,
        tracking_key=0x1111,
        first_name=u"Req",
        club=club,
    )
    mate = create_pilot(
        db_session,
        user_id=20,
        tracking_key=0x2222,
        first_name=u"Mate",
        club=club,
    )
    Follower.follow(requester, mate)
    db_session.commit()
    _add_fix(db_session, mate, fix_time)

    flags = _server.TRAFFIC_FLAG_FOLLOWEES | _server.TRAFFIC_FLAG_CLUB
    message = create_traffic_request_message(requester.tracking_key, flags)
    replies = capture_replies(server)

    with immobilus(now):
        server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_TRAFFIC_ONE_FIX]


def test_traffic_request_no_flags_ignored(server, test_user):
    """TRAFFIC_REQUEST without FOLLOWEES/CLUB flags is ignored"""
    message = create_traffic_request_message(test_user.tracking_key, 0)
    replies = capture_replies(server)
    server.handle(message, HOST_PORT)
    assert replies == []


def test_traffic_request_filters_who_and_what(server, db_session):
    """Traffic omits delayed, stale, own, and unrelated fixes; keeps newest per pilot"""
    now = datetime(2024, 6, 15, 12, 0, 0)

    club = Club(name=u"Club")
    club.id = 3
    db_session.add(club)
    db_session.commit()

    requester = create_pilot(
        db_session,
        user_id=10,
        tracking_key=0x1111,
        first_name=u"Req",
        club=club,
    )
    followee = create_pilot(
        db_session,
        user_id=20,
        tracking_key=0x2222,
        first_name=u"Fol",
        club=club,
    )
    stranger = create_pilot(
        db_session, user_id=30, tracking_key=0x3333, first_name=u"Str"
    )
    delayed = create_pilot(
        db_session, user_id=40, tracking_key=0x4444, first_name=u"Del"
    )
    Follower.follow(requester, followee)
    Follower.follow(requester, delayed)
    db_session.commit()

    # Older then newer visible fix for the followee; only the newest should remain.
    _add_fix(db_session, followee, now - timedelta(minutes=20), altitude=1000)
    _add_fix(db_session, followee, now - timedelta(minutes=5), altitude=2000)

    # Requester's own fix must never appear.
    _add_fix(db_session, requester, now - timedelta(minutes=1), altitude=3000)

    # Neither followed nor in the club.
    _add_fix(db_session, stranger, now - timedelta(minutes=2), altitude=4000)

    # Still hidden by tracking delay (time_visible in the future).
    _add_fix(
        db_session,
        delayed,
        now - timedelta(minutes=3),
        time_visible=now + timedelta(minutes=30),
        altitude=5000,
    )

    # Older than the 2-hour maximum age, even though followed.
    ancient = create_pilot(
        db_session, user_id=50, tracking_key=0x5555, first_name=u"Old"
    )
    Follower.follow(requester, ancient)
    db_session.commit()
    _add_fix(db_session, ancient, now - timedelta(hours=3), altitude=6000)

    # FOLLOWEES|CLUB so the requester's own club fix is in scope without the
    # pilot_id != requester filter (FOLLOWEES alone would not include it).
    flags = _server.TRAFFIC_FLAG_FOLLOWEES | _server.TRAFFIC_FLAG_CLUB
    message = create_traffic_request_message(requester.tracking_key, flags)
    replies = capture_replies(server)

    with immobilus(now):
        server.handle(message, HOST_PORT)

    assert len(replies) == 1
    assert _traffic_records(replies[0]) == [
        (followee.id, 11 * 3600000 + 55 * 60000, 2000)
    ]


def test_traffic_request_across_utc_midnight(server, db_session):
    """TRAFFIC_RESPONSE keeps a pre-midnight fix when the request is after midnight"""
    now = datetime(2024, 6, 15, 0, 5, 0)
    fix_time = datetime(2024, 6, 14, 23, 50, 0, 250000)

    requester = create_pilot(
        db_session, user_id=10, tracking_key=0x1111, first_name=u"Req"
    )
    followee = create_pilot(
        db_session, user_id=20, tracking_key=0x2222, first_name=u"Fol"
    )
    Follower.follow(requester, followee)
    db_session.commit()
    _add_fix(db_session, followee, fix_time)

    message = create_traffic_request_message(
        requester.tracking_key, _server.TRAFFIC_FLAG_FOLLOWEES
    )
    replies = capture_replies(server)

    with immobilus(now):
        server.handle(message, HOST_PORT)

    assert replies == [EXPECTED_TRAFFIC_ACROSS_MIDNIGHT]


def _stored_fix_fields(fix):
    return {
        "location": fix.location.to_wkt() if fix.location_wkt is not None else None,
        "track": fix.track,
        "ground_speed": fix.ground_speed,
        "airspeed": fix.airspeed,
        "altitude": fix.altitude,
        "vario": fix.vario,
        "engine_noise_level": fix.engine_noise_level,
    }


_EMPTY_FIX_FIELDS = {
    "location": None,
    "track": None,
    "ground_speed": None,
    "airspeed": None,
    "altitude": None,
    "vario": None,
    "engine_noise_level": None,
}


@pytest.mark.parametrize(
    "flag_kwargs,expected_fields",
    [
        ({}, {}),
        (dict(latitude=51.5, longitude=6.25), {"location": "POINT(6.25 51.5)"}),
        (dict(track=180), {"track": 180}),
        (dict(ground_speed=12.5), {"ground_speed": 12.5}),
        (dict(airspeed=14.25), {"airspeed": 14.25}),
        (dict(altitude=1500), {"altitude": 1500}),
        (dict(vario=-1.5), {"vario": -1.5}),
        (dict(enl=42), {"engine_noise_level": 42}),
    ],
    ids=[
        "no_flags",
        "location",
        "track",
        "ground_speed",
        "airspeed",
        "altitude",
        "vario",
        "enl",
    ],
)
def test_fix_individual_flags(server, test_user, flag_kwargs, expected_fields):
    """Each FIX flag alone stores only that field; others stay unset"""
    now = datetime(2013, 1, 1, 12, 0, 0)
    now_s = ((now.hour * 60) + now.minute) * 60 + now.second
    message = create_fix_message(test_user.tracking_key, now_s * 1000, **flag_kwargs)

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now
        server.handle(message, HOST_PORT)

    expected = dict(_EMPTY_FIX_FIELDS)
    expected.update(expected_fields)

    fix = TrackingFix.query().one()
    assert fix.time == now
    assert _stored_fix_fields(fix) == expected


def test_fix_subsecond_time_truncation(server, test_user):
    """FIX with millisecond precision stores whole seconds plus packet microseconds.

    The clock is frozen with non-zero microseconds and the packet carries
    millisecond precision. time_of_day_ms / 1000 truncates to whole seconds
    before the delta is applied; microseconds come from the packet.
    """
    now = datetime(2013, 1, 1, 12, 34, 56, 500000)
    time_of_day_ms = ((12 * 60) + 34) * 60 * 1000 + 56 * 1000 + 789
    message = create_fix_message(test_user.tracking_key, time_of_day_ms)

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now
        server.handle(message, HOST_PORT)

    fix = TrackingFix.query().one()
    assert fix.time == datetime(2013, 1, 1, 12, 34, 56, 789000)


def test_fix_subsecond_at_future_window_edge(server, test_user):
    """FIX at +180s with leftover ms stays inside the acceptance window.

    time_of_day_ms / 1000 must truncate to whole seconds. A float division
    would make diff_s = 180.999 and reject the packet at the +180s edge.
    """
    now = datetime(2013, 1, 1, 12, 0, 0)
    # 12:03:00.999 -> truncates to +180s (accepted); float would be +180.999
    time_of_day_ms = (12 * 3600 + 3 * 60) * 1000 + 999
    message = create_fix_message(test_user.tracking_key, time_of_day_ms)

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now
        server.handle(message, HOST_PORT)

    fix = TrackingFix.query().one()
    assert fix.time == datetime(2013, 1, 1, 12, 3, 0, 999000)


def test_midnight_rollover_with_milliseconds(server, test_user):
    """Midnight-crossing FIX keeps millisecond precision from the packet"""
    now = datetime(2024, 6, 15, 0, 5, 0, 100000)
    # 23:50:00.250 previous day — within the -1800s window
    fix_time_ms = (23 * 3600 + 50 * 60) * 1000 + 250
    message = create_fix_message(test_user.tracking_key, fix_time_ms)

    with patch("skylines.tracking.server.datetime") as dt_mock:
        dt_mock.utcnow.return_value = now
        server.handle(message, HOST_PORT)

    fix = TrackingFix.query().one()
    assert fix.time == datetime(2024, 6, 14, 23, 50, 0, 250000)


def _corrupt_crc(message):
    return message[:4] + b"\x00\x00" + message[6:]


@pytest.mark.parametrize(
    "build_message",
    [
        lambda: b"\x00" * 8,
        lambda: set_crc(
            struct.pack("!IHHQ", 0xDEADBEEF, 0, _server.TYPE_PING, 0) + b"\x00" * 8
        ),
        lambda: _corrupt_crc(
            set_crc(
                struct.pack("!IHHQHHI", _server.MAGIC, 0, _server.TYPE_PING, 0, 1, 0, 0)
            )
        ),
        lambda: create_header_message(_server.TYPE_PING, 0, b"\x00" * 4),
        lambda: create_header_message(_server.TYPE_FIX, 123456, b"\x00" * 16),
        lambda: create_header_message(
            _server.TYPE_TRAFFIC_REQUEST, 123456, b"\x00" * 4
        ),
        lambda: create_header_message(
            _server.TYPE_USER_NAME_REQUEST, 123456, b"\x00" * 4
        ),
        lambda: create_header_message(99, 0, b"\x00" * 8),
        lambda: create_header_message(_server.TYPE_ACK, 0, b"\x00" * 8),
    ],
    ids=[
        "too_short",
        "wrong_magic",
        "bad_crc",
        "ping_wrong_payload_len",
        "fix_wrong_payload_len",
        "traffic_wrong_payload_len",
        "username_wrong_payload_len",
        "unknown_type",
        "ack_type_unhandled",
    ],
)
def test_ignored_packets(server, test_user, build_message):
    """Malformed or unhandled packets produce no reply and no stored fix"""
    replies = capture_replies(server)
    server.handle(build_message(), HOST_PORT)
    assert replies == []
    assert TrackingFix.query().count() == 0


def test_traffic_and_username_unknown_key_ignored(server):
    """TRAFFIC/USER_NAME requests with an unknown tracking key are ignored"""
    traffic = create_traffic_request_message(0xDEAD, _server.TRAFFIC_FLAG_FOLLOWEES)
    username = create_user_name_request_message(0xDEAD, 1)

    replies = capture_replies(server)
    server.handle(traffic, HOST_PORT)
    server.handle(username, HOST_PORT)
    assert replies == []


def test_serve_forever_requires_app(server):
    """serve_forever raises when no application is registered"""
    server.app = None
    with pytest.raises(RuntimeError) as excinfo:
        server.serve_forever()
    assert "application not registered" in str(excinfo.value)
