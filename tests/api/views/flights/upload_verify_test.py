# -*- coding: utf-8 -*-
from datetime import datetime

import pytest
from immobilus import immobilus

try:
    from unittest.mock import call, patch
except ImportError:
    from mock import call, patch

from skylines.worker.celery import BROKER_CONNECTION_ERRORS
from skylines.model import Flight
from skylines.worker import tasks

from tests.api import auth_for
from tests.data import add_fixtures, aircraft_models, clubs, flights, igcs, users


VERIFY_URL = "/flights/upload/verify"


def _private_flight(owner, **kwargs):
    """Build a writable private flight with scoring times already set."""
    defaults = dict(
        igc_file=igcs.simple(owner=owner),
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        club=owner.club,
    )
    defaults.update(kwargs)
    return flights.filled(**defaults)


def _reload(db_session, flight_id):
    # Discard uncommitted view mutations so we read what was actually committed.
    db_session.rollback()
    return Flight.get(flight_id)


def test_verify_success_updates_flights_and_queues_tasks(db_session, client):
    lva = clubs.lva()
    sfn = clubs.sfn()
    john = users.john(club=lva)
    jane = users.jane(club=lva)
    max_user = users.max(club=sfn)
    ask13 = aircraft_models.ask13()
    hornet = aircraft_models.hornet()

    flight_a = _private_flight(
        john,
        registration=u"D-OLD1",
        competition_id=u"AA",
        time_modified=datetime(2016, 12, 31, 22, 23, 45),
    )
    flight_b = _private_flight(
        john,
        igc_file=igcs.filled(owner=john),
        model=ask13,
        registration=u"D-OLD2",
        competition_id=u"BB",
        club=lva,
        time_modified=datetime(2016, 12, 31, 22, 23, 45),
    )
    add_fixtures(
        db_session, lva, sfn, john, jane, max_user, ask13, hornet, flight_a, flight_b
    )

    payload = [
        {
            u"id": flight_a.id,
            u"pilotId": max_user.id,
            u"copilotId": jane.id,
            u"pilotName": u"J\u00fcrgen M\u00fcller",
            u"modelId": hornet.id,
            u"registration": u"D-1234",
            u"competitionId": u"JM",
            u"takeoffTime": u"2016-12-30T10:01:02+00:00",
            u"scoreStartTime": u"2016-12-30T10:15:30+00:00",
            u"scoreEndTime": u"2016-12-30T15:45:00+00:00",
            u"landingTime": u"2016-12-30T16:00:10+00:00",
        },
        {
            u"id": flight_b.id,
            # pilot unchanged — club_id must stay on LVA
            u"pilotId": john.id,
            u"pilotName": u"J\u00fcrgen M\u00fcller",
            u"registration": u"D-5678",
            u"competitionId": u"JD",
        },
    ]

    with immobilus("2017-01-02 15:30:00"), patch.object(
        tasks.analyse_flight, "delay", return_value=None
    ) as analyse_mock, patch.object(
        tasks.find_meetings, "delay", return_value=None
    ) as meetings_mock:
        res = client.post(VERIFY_URL, headers=auth_for(john), json=payload)

    assert res.status_code == 200
    assert res.json == {}

    analyse_mock.assert_has_calls(
        [call(flight_a.id), call(flight_b.id)], any_order=True
    )
    meetings_mock.assert_has_calls(
        [call(flight_a.id), call(flight_b.id)], any_order=True
    )
    assert analyse_mock.call_count == 2
    assert meetings_mock.call_count == 2

    stored_a = _reload(db_session, flight_a.id)
    stored_b = _reload(db_session, flight_b.id)

    assert stored_a.pilot_id == max_user.id
    assert stored_a.co_pilot_id == jane.id
    assert stored_a.pilot_name == u"J\u00fcrgen M\u00fcller"
    assert stored_a.model_id == hornet.id
    assert stored_a.registration == u"D-1234"
    assert stored_a.competition_id == u"JM"
    assert stored_a.takeoff_time == datetime(2016, 12, 30, 10, 1, 2)
    assert stored_a.scoring_start_time == datetime(2016, 12, 30, 10, 15, 30)
    assert stored_a.scoring_end_time == datetime(2016, 12, 30, 15, 45, 0)
    assert stored_a.landing_time == datetime(2016, 12, 30, 16, 0, 10)
    assert stored_a.privacy_level == Flight.PrivacyLevel.PUBLIC
    assert stored_a.time_modified == datetime(2017, 1, 2, 15, 30, 0)
    # Pilot changed to Max → club follows Max's club
    assert stored_a.club_id == sfn.id

    assert stored_b.pilot_id == john.id
    assert stored_b.pilot_name == u"J\u00fcrgen M\u00fcller"
    assert stored_b.registration == u"D-5678"
    assert stored_b.competition_id == u"JD"
    assert stored_b.privacy_level == Flight.PrivacyLevel.PUBLIC
    assert stored_b.time_modified == datetime(2017, 1, 2, 15, 30, 0)
    # Pilot unchanged → club stays on the original club
    assert stored_b.club_id == lva.id


def test_verify_strips_timezone_without_converting(db_session, client):
    """Timezone-aware times are stored as naive values with the wall clock kept.

    `verify()` calls `replace(tzinfo=None)` and does not convert to UTC, so a
    +02:00 offset keeps the local hour rather than shifting to 11:12:23 UTC.
    This records a known bug: https://github.com/skylines-project/skylines/issues/2783
    """
    john = users.john()
    flight = _private_flight(john)
    add_fixtures(db_session, john, flight)

    payload = [
        {
            u"id": flight.id,
            u"takeoffTime": u"2016-12-30T13:12:23+02:00",
            u"scoreStartTime": u"2016-12-30T13:17:23+02:00",
            u"scoreEndTime": u"2016-12-30T18:04:40+02:00",
            u"landingTime": u"2016-12-30T18:15:40+02:00",
        }
    ]

    with patch.object(tasks.analyse_flight, "delay", return_value=None), patch.object(
        tasks.find_meetings, "delay", return_value=None
    ):
        res = client.post(VERIFY_URL, headers=auth_for(john), json=payload)

    assert res.status_code == 200
    assert res.json == {}

    stored = _reload(db_session, flight.id)
    assert stored.takeoff_time == datetime(2016, 12, 30, 13, 12, 23)
    assert stored.takeoff_time.tzinfo is None
    assert stored.scoring_start_time == datetime(2016, 12, 30, 13, 17, 23)
    assert stored.scoring_end_time == datetime(2016, 12, 30, 18, 4, 40)
    assert stored.landing_time == datetime(2016, 12, 30, 18, 15, 40)


@pytest.mark.parametrize("error_type", BROKER_CONNECTION_ERRORS)
def test_verify_broker_connection_error_still_commits(db_session, client, error_type):
    john = users.john()
    flight = _private_flight(john)
    add_fixtures(db_session, john, flight)

    payload = [{u"id": flight.id, u"registration": u"D-REDIS"}]

    with patch.object(
        tasks.analyse_flight, "delay", side_effect=error_type("down")
    ), patch.object(tasks.find_meetings, "delay", return_value=None) as meetings_mock:
        res = client.post(VERIFY_URL, headers=auth_for(john), json=payload)

    assert res.status_code == 200
    assert res.json == {}
    # find_meetings is not reached once analyse_flight.delay raises
    assert meetings_mock.call_count == 0

    stored = _reload(db_session, flight.id)
    assert stored.registration == u"D-REDIS"
    assert stored.privacy_level == Flight.PrivacyLevel.PUBLIC


def test_verify_no_json_body(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    # No JSON content-type → request.get_json() returns None inside verify().
    # (An empty body with Content-Type: application/json is rejected by Flask
    # before the view runs, with a different 400 payload.)
    res = client.post(VERIFY_URL, headers=auth_for(john))

    assert res.status_code == 400
    assert res.json == {u"error": u"invalid-request"}
    assert _reload(db_session, flight.id).registration == u"D-KEEP"


def test_verify_null_json_body(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        data="null",
        content_type="application/json",
    )

    assert res.status_code == 400
    assert res.json == {u"error": u"invalid-request"}
    assert _reload(db_session, flight.id).registration == u"D-KEEP"


def test_verify_validation_failed(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP", competition_id=u"OK")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[{u"id": flight.id, u"competitionId": u"TOOLONG"}],
    )

    assert res.status_code == 422
    assert res.json == {
        u"error": u"validation-failed",
        u"fields": {u"0": {u"competitionId": [u"Longer than maximum length 5."]}},
    }
    stored = _reload(db_session, flight.id)
    assert stored.registration == u"D-KEEP"
    assert stored.competition_id == u"OK"
    assert stored.privacy_level == Flight.PrivacyLevel.PRIVATE


def test_verify_id_missing(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[{u"registration": u"D-NEW"}],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"id-missing"}
    assert _reload(db_session, flight.id).registration == u"D-KEEP"


def test_verify_unknown_flight_nonexistent(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[{u"id": flight.id + 999, u"registration": u"D-NEW"}],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-flight"}
    assert _reload(db_session, flight.id).registration == u"D-KEEP"


def test_verify_unknown_flight_not_writable(db_session, client):
    john = users.john()
    jane = users.jane()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, jane, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(jane),
        json=[{u"id": flight.id, u"registration": u"D-NEW"}],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-flight"}
    assert _reload(db_session, flight.id).registration == u"D-KEEP"


def test_verify_unknown_pilot(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[{u"id": flight.id, u"pilotId": 99999}],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-pilot"}
    assert _reload(db_session, flight.id).registration == u"D-KEEP"
    assert _reload(db_session, flight.id).pilot_id == john.id


def test_verify_unknown_copilot(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[{u"id": flight.id, u"copilotId": 99999}],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-copilot"}
    assert _reload(db_session, flight.id).co_pilot_id is None


def test_verify_unknown_aircraft_model(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[{u"id": flight.id, u"modelId": 99999}],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-aircraft-model"}
    assert _reload(db_session, flight.id).model_id is None


def test_verify_invalid_times(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)
    original_takeoff = flight.takeoff_time

    res = client.post(
        VERIFY_URL,
        headers=auth_for(john),
        json=[
            {
                u"id": flight.id,
                u"takeoffTime": u"2016-12-30T16:15:40+00:00",
                u"scoreStartTime": u"2016-12-30T11:17:23+00:00",
                u"scoreEndTime": u"2016-12-30T16:04:40+00:00",
                u"landingTime": u"2016-12-30T11:12:23+00:00",
            }
        ],
    )

    assert res.status_code == 422
    assert res.json == {u"error": u"invalid-times"}
    stored = _reload(db_session, flight.id)
    assert stored.registration == u"D-KEEP"
    assert stored.takeoff_time == original_takeoff
    assert stored.privacy_level == Flight.PrivacyLevel.PRIVATE


def test_verify_no_auth(db_session, client):
    john = users.john()
    flight = _private_flight(john, registration=u"D-KEEP")
    add_fixtures(db_session, john, flight)

    res = client.post(VERIFY_URL, json=[{u"id": flight.id, u"registration": u"D-NEW"}])

    assert res.status_code == 401
    assert _reload(db_session, flight.id).registration == u"D-KEEP"


def test_verify_partial_failure_rolls_back_and_skips_tasks(db_session, client):
    john = users.john()
    flight_ok = _private_flight(john, registration=u"D-OK")
    flight_bad = _private_flight(
        john, igc_file=igcs.filled(owner=john), registration=u"D-BAD"
    )
    add_fixtures(db_session, john, flight_ok, flight_bad)

    payload = [
        {u"id": flight_ok.id, u"registration": u"D-CHANGED"},
        {u"id": flight_bad.id, u"pilotId": 99999},
    ]

    with patch.object(
        tasks.analyse_flight, "delay", return_value=None
    ) as analyse_mock, patch.object(
        tasks.find_meetings, "delay", return_value=None
    ) as meetings_mock:
        res = client.post(VERIFY_URL, headers=auth_for(john), json=payload)

    assert res.status_code == 422
    assert res.json == {u"error": u"unknown-pilot"}
    assert analyse_mock.call_count == 0
    assert meetings_mock.call_count == 0

    assert _reload(db_session, flight_ok.id).registration == u"D-OK"
    assert (
        _reload(db_session, flight_ok.id).privacy_level == Flight.PrivacyLevel.PRIVATE
    )
    assert _reload(db_session, flight_bad.id).registration == u"D-BAD"
    assert _reload(db_session, flight_bad.id).pilot_id == john.id
