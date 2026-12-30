"""Record find_meetings Celery task behaviour."""
from __future__ import absolute_import

from datetime import date, datetime, timedelta

from geoalchemy2.shape import from_shape

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch
from shapely.geometry import LineString

from skylines.model import FlightMeetings, FlightPathChunks
from skylines.worker import tasks
from tests.data import igcs, users
from tests.worker.conftest import add_recorded_flight


def _prepare_flight_paths(*flights_list):
    for flight in flights_list:
        assert flight.update_flight_path()


def test_find_meetings_stores_meeting_and_is_idempotent(db_session, files_folder, john):
    jane = users.jane()
    db_session.add(jane)
    db_session.flush()

    flight_a = add_recorded_flight(
        db_session,
        john,
        igcs.simple_path,
        filename="meet_a.igc",
        md5="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    )
    flight_b = add_recorded_flight(
        db_session,
        jane,
        igcs.simple_path,
        filename="meet_b.igc",
        md5="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    )
    db_session.commit()

    _prepare_flight_paths(flight_a, flight_b)
    # The task only refreshes chunks for the source flight; the other flight
    # must already have FlightPathChunks rows (as after a prior find_meetings).
    assert FlightPathChunks.update_flight_path(flight_b)
    db_session.commit()

    tasks.find_meetings.run(flight_a.id)

    meetings = FlightMeetings.query().order_by(FlightMeetings.id).all()
    assert len(meetings) == 1
    meeting = meetings[0]
    assert {meeting.source_id, meeting.destination_id} == {flight_a.id, flight_b.id}
    assert meeting.start_time == datetime(2011, 6, 18, 9, 11, 23)
    assert meeting.end_time == datetime(2011, 6, 18, 9, 15, 40)

    chunks = FlightPathChunks.query().order_by(FlightPathChunks.flight_id).all()
    assert len(chunks) == 2
    by_flight = dict((chunk.flight_id, chunk) for chunk in chunks)
    for flight_id in (flight_a.id, flight_b.id):
        chunk = by_flight[flight_id]
        assert chunk.start_time == datetime(2011, 6, 18, 9, 7, 49)
        assert chunk.end_time == datetime(2011, 6, 18, 9, 15, 40)
        assert len(chunk.timestamps) == 56

    tasks.find_meetings.run(flight_a.id)
    assert FlightMeetings.query().count() == 1


def test_find_meetings_with_no_nearby_flight(db_session, files_folder, john):
    jane = users.jane()
    db_session.add(jane)
    db_session.flush()

    flight_a = add_recorded_flight(
        db_session,
        john,
        igcs.simple_path,
        filename="far_a.igc",
        md5="cccccccccccccccccccccccccccccccc",
    )
    flight_b = add_recorded_flight(
        db_session,
        jane,
        igcs.hornet_path,
        filename="far_b.igc",
        md5="dddddddddddddddddddddddddddddddd",
        igc_kwargs=dict(date_utc=date(2018, 4, 14)),
        date_local=date(2018, 4, 14),
        takeoff_time=datetime(2018, 4, 14, 10, 13, 55),
        landing_time=datetime(2018, 4, 14, 13, 19, 19),
    )
    db_session.commit()

    _prepare_flight_paths(flight_a, flight_b)
    assert FlightPathChunks.update_flight_path(flight_b)
    db_session.commit()

    tasks.find_meetings.run(flight_a.id)

    assert FlightMeetings.query().count() == 0
    assert FlightPathChunks.query().filter_by(flight_id=flight_a.id).count() >= 1


def test_find_meetings_crossing_utc_midnight(db_session, files_folder, john):
    jane = users.jane()
    db_session.add(jane)
    db_session.flush()

    flight_a = add_recorded_flight(
        db_session,
        john,
        igcs.simple_path,
        filename="mid_a.igc",
        md5="eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
    )
    flight_b = add_recorded_flight(
        db_session,
        jane,
        igcs.simple_path,
        filename="mid_b.igc",
        md5="ffffffffffffffffffffffffffffffff",
    )

    start = datetime(2011, 6, 18, 23, 58, 0)
    end = datetime(2011, 6, 19, 0, 2, 0)
    times = [start + timedelta(seconds=30 * i) for i in range(9)]
    coords_a = [(8.0 + 0.0001 * i, 50.0) for i in range(9)]
    coords_b = [(8.0 + 0.0001 * i, 50.0005) for i in range(9)]

    for flight, coords in ((flight_a, coords_a), (flight_b, coords_b)):
        flight.takeoff_time = start
        flight.landing_time = end
        flight.timestamps = times
        flight.locations = from_shape(LineString(coords), srid=4326)

        chunk = FlightPathChunks(flight=flight)
        chunk.timestamps = times
        chunk.start_time = times[0]
        chunk.end_time = times[-1]
        chunk.locations = from_shape(LineString(coords), srid=4326)
        db_session.add(chunk)

    db_session.commit()

    # Keep the made-up chunks; find_meetings would otherwise rebuild from IGC.
    with patch.object(FlightPathChunks, "update_flight_path", return_value=True):
        tasks.find_meetings.run(flight_a.id)

    meetings = FlightMeetings.query().all()
    assert len(meetings) == 1
    meeting = meetings[0]
    assert meeting.start_time == start
    assert meeting.end_time == end
    assert meeting.start_time.date() != meeting.end_time.date()
