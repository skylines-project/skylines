import pytest
from mock import Mock, patch

from skylines.database import db
from skylines.model import TrackingFix

import struct
from skylines.tracking import server as _server
from skylines.tracking.crc import set_crc, check_crc
from datetime import datetime, timedelta
from sqlalchemy.exc import SQLAlchemyError

HOST_PORT = ("127.0.0.1", 5597)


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
