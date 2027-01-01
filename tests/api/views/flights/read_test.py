from datetime import datetime

import pytest
from pytest_voluptuous import S
from voluptuous.validators import Unordered

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

from skylines.worker.celery import BROKER_CONNECTION_ERRORS
from skylines.model import FlightMeetings, Flight
from skylines.worker import tasks
from tests.api import auth_for
from tests.voluptuous import Approx
from tests.data import (
    add_fixtures,
    igcs,
    flights,
    clubs,
    users,
    aircraft_models,
    airports,
    traces,
    flight_comments,
    contest_legs,
    flight_phases,
)


def expected_basic_flight_json(flight):
    return {
        "id": flight.id,
        "timeCreated": "2011-06-19T11:23:45+00:00",
        "pilot": {"id": flight.pilot.id, "name": "John Doe"},
        "pilotName": None,
        "copilot": None,
        "copilotName": None,
        "club": None,
        "model": None,
        "registration": None,
        "competitionId": None,
        "scoreDate": "2011-06-18",
        "takeoffTime": "2011-06-18T09:11:23+00:00",
        "scoreStartTime": None,
        "scoreEndTime": None,
        "landingTime": "2011-06-18T09:15:40+00:00",
        "takeoffAirport": None,
        "landingAirport": None,
        "distance": None,
        "triangleDistance": None,
        "rawScore": None,
        "score": None,
        "speed": None,
        "privacyLevel": 0,
        "igcFile": {
            "owner": {"id": flight.igc_file.owner.id, "name": "John Doe"},
            "filename": "simple.igc",
            "registration": None,
            "competitionId": None,
            "model": None,
            "date": "2011-06-18",
            "weglideStatus": None,
            "weglideData": None,
        },
    }


def test_basic_flight(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {"flight": expected_basic_flight_json(flight)}


@pytest.mark.parametrize("error_type", BROKER_CONNECTION_ERRORS)
def test_read_falls_back_to_synchronous_analysis_on_broker_error(
    db_session, client, error_type
):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()), needs_analysis=True)
    add_fixtures(db_session, flight)

    with patch.object(
        tasks.analyse_flight, "delay", side_effect=error_type("down")
    ), patch("skylines.api.views.flights.analyse_flight") as analyse:
        res = client.get("/flights/{id}".format(id=flight.id))

    assert res.status_code == 200
    analyse.assert_called_once_with(flight)


def test_basic_flight_json(db_session, client):
    # add user
    john = users.john()
    db_session.add(john)
    db_session.commit()

    # upload flight
    data = dict(pilotId=john.id, files=(igcs.simple_path,))
    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 200
    flight_id = res.json["results"][0]["flight"]["id"]

    res = client.get("/flights/{id}/json".format(id=flight_id), headers=auth_for(john))
    assert res.status_code == 200
    assert res.json == S(
        {
            "additional": {
                "competition_id": None,
                "model": None,
                "registration": "LY-KDR",
            },
            # XCSoar 0.7.0 and upstream differ by 1 m at one point
            "barogram_h": "cH??D?EKOk@m@W}@k@OGUIEg@c@S[KIKKKI[]_@a@WSGYQk@",
            "barogram_t": "ik_A{B{@gASISSg@]S]]IIIIMIIISIIISIIIIIIIIIIII",
            "contests": Unordered(
                [
                    {
                        "name": "olc_plus triangle",
                        "times": "{y_AgBeAyAS",
                        "turnpoints": "mejkIyljwC~_@{y@}~@dp@|j@t{AnEgJ",
                    },
                    {
                        "name": "olc_plus classic",
                        "times": "ur_AeHg@]g@eAg@",
                        "turnpoints": "ypokI{wowCdsEhzDyFcjAu_@]g^bq@v[d{AtTwI",
                    },
                ]
            ),
            "elevations_h": "",
            "elevations_t": "",
            "enl": "",
            "geoid": Approx(25.15502072293512),
            "points": "syokIm|owC????lYxKbQrIrGlBlPjH|N`Kn[l[tRjZ~LrPpRz^tP|`@lFnHrG`CvGz@xDYjCiI`@cQq@mVgBmQgFwVcNjAkMhDuHrGwNrWyDzOOzPh@fQ`B~OpCfMxDbJxEtGtF~CrFz@pFk@`CsAlAsG",
            "sfid": int,
        }
    )


def test_filled_flight(db_session, client):
    lva = clubs.lva()
    john = users.john(club=lva)
    jane = users.jane()
    flight = flights.filled(
        pilot=john,
        pilot_name="johnny_d",
        co_pilot=jane,
        co_pilot_name="jane",
        club=lva,
        model=aircraft_models.nimeta(),
        takeoff_airport=airports.meiersberg(),
        landing_airport=airports.merzbrueck(),
        igc_file=igcs.filled(owner=john),
    )
    add_fixtures(db_session, flight, traces.olc_classic(flight=flight))

    res = client.get("/flights/{id}".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": {
            "id": flight.id,
            "timeCreated": "2016-12-30T11:23:45+00:00",
            "pilot": {"id": john.id, "name": "John Doe"},
            "pilotName": "johnny_d",
            "copilot": {"id": jane.id, "name": "Jane Doe"},
            "copilotName": "jane",
            "club": {"id": lva.id, "name": "LV Aachen"},
            "model": {
                "id": flight.model_id,
                "name": "Nimeta",
                "type": "glider",
                "index": 112,
            },
            "registration": "D-1234",
            "competitionId": "701",
            "scoreDate": "2011-06-18",
            "takeoffTime": "2016-12-30T11:12:23+00:00",
            "scoreStartTime": "2016-12-30T11:17:23+00:00",
            "scoreEndTime": "2016-12-30T16:04:40+00:00",
            "landingTime": "2016-12-30T16:15:40+00:00",
            "takeoffAirport": {
                "id": flight.takeoff_airport.id,
                "name": "Meiersberg",
                "countryCode": "DE",
            },
            "landingAirport": {
                "id": flight.landing_airport.id,
                "name": "Aachen Merzbruck",
                "countryCode": "DE",
            },
            "distance": 512,
            "triangleDistance": 432,
            "rawScore": 799.0,
            "score": 713.3928571428571,
            "speed": 30.84579717542964,
            "privacyLevel": 0,
            "igcFile": {
                "owner": {"id": john.id, "name": "John Doe"},
                "filename": "abc1234d.igc",
                "registration": "D-4449",
                "competitionId": "TH",
                "model": "Hornet",
                "date": "2017-01-15",
                "weglideStatus": None,
                "weglideData": None,
            },
        }
    }


def test_empty_extended(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": expected_basic_flight_json(flight),
        "near_flights": [],
        "comments": [],
        "contest_legs": {"classic": [], "triangle": []},
        "phases": [],
        "performance": {"circling": [], "cruise": {}},
    }


def test_comments(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    comment1 = flight_comments.yeah(flight=flight)
    comment2 = flight_comments.emoji(flight=flight)
    comment3 = flight_comments.yeah(
        flight=flight, user=flight.igc_file.owner, text="foo"
    )
    comment4 = flight_comments.yeah(flight=flight, text="bar")
    comment5 = flight_comments.yeah(flight=flight, user=users.jane(), text="baz")
    add_fixtures(db_session, flight, comment1, comment2, comment3, comment4, comment5)

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": expected_basic_flight_json(flight),
        "near_flights": [],
        "comments": [
            {"id": comment1.id, "user": None, "text": "Yeah!"},
            {"id": comment2.id, "user": None, "text": "\U0001f44d"},
            {
                "id": comment3.id,
                "user": {"id": comment3.user.id, "name": "John Doe"},
                "text": "foo",
            },
            {"id": comment4.id, "user": None, "text": "bar"},
            {
                "id": comment5.id,
                "user": {"id": comment5.user.id, "name": "Jane Doe"},
                "text": "baz",
            },
        ],
        "contest_legs": {"classic": [], "triangle": []},
        "phases": [],
        "performance": {"circling": [], "cruise": {}},
    }


def test_meetings(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    flight2 = flights.one(igc_file=igcs.simple(owner=users.jane(), md5="foobar"))
    meeting1 = FlightMeetings(
        source=flight,
        destination=flight2,
        start_time=datetime(2016, 4, 3, 12, 34, 56),
        end_time=datetime(2016, 4, 3, 12, 38, 1),
    )
    meeting2 = FlightMeetings(
        source=flight2,
        destination=flight,
        start_time=datetime(2016, 4, 3, 12, 56, 36),
        end_time=datetime(2016, 4, 3, 13, 1, 31),
    )
    add_fixtures(db_session, flight, flight2, meeting1, meeting2)

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": expected_basic_flight_json(flight),
        "near_flights": [
            {
                "flight": {
                    "id": flight2.id,
                    "pilot": {"id": flight2.pilot.id, "name": "Jane Doe"},
                    "pilotName": None,
                    "copilot": None,
                    "copilotName": None,
                    "model": None,
                    "registration": None,
                    "competitionId": None,
                    "igcFile": {
                        "filename": "simple.igc",
                        "date": "2011-06-18",
                        "registration": None,
                        "owner": {
                            "id": flight2.igc_file.owner.id,
                            "name": "Jane Doe",
                        },
                        "model": None,
                        "competitionId": None,
                        "weglideStatus": None,
                        "weglideData": None,
                    },
                },
                "times": [
                    {
                        "start": "2016-04-03T12:34:56+00:00",
                        "end": "2016-04-03T12:38:01+00:00",
                    },
                    {
                        "start": "2016-04-03T12:56:36+00:00",
                        "end": "2016-04-03T13:01:31+00:00",
                    },
                ],
            }
        ],
        "comments": [],
        "contest_legs": {"classic": [], "triangle": []},
        "phases": [],
        "performance": {"circling": [], "cruise": {}},
    }


def test_contest_legs(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    leg1 = contest_legs.first(flight=flight)
    leg2 = contest_legs.empty(flight=flight)
    leg3 = contest_legs.first(flight=flight, trace_type="triangle")
    add_fixtures(db_session, flight, leg1, leg2, leg3)

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": expected_basic_flight_json(flight),
        "near_flights": [],
        "comments": [],
        "contest_legs": {
            "classic": [
                {
                    "distance": 234833.0,
                    "duration": 2880,
                    "start": 33383,
                    "climbDuration": 5252,
                    "climbHeight": 6510.0,
                    "cruiseDistance": 241148.0,
                    "cruiseHeight": -6491.0,
                },
                {
                    "distance": None,
                    "duration": 480,
                    "start": 36743,
                    "climbDuration": None,
                    "climbHeight": None,
                    "cruiseDistance": None,
                    "cruiseHeight": None,
                },
            ],
            "triangle": [
                {
                    "distance": 234833.0,
                    "duration": 2880,
                    "start": 33383,
                    "climbDuration": 5252,
                    "climbHeight": 6510.0,
                    "cruiseDistance": 241148.0,
                    "cruiseHeight": -6491.0,
                }
            ],
        },
        "phases": [],
        "performance": {"circling": [], "cruise": {}},
    }


def test_performance(db_session, client):
    flight = flights.one(igc_file=igcs.simple(owner=users.john()))
    add_fixtures(
        db_session,
        flight,
        flight_phases.cruise(flight=flight),
        flight_phases.circling(flight=flight),
        flight_phases.circling_left(flight=flight),
        flight_phases.circling_right(flight=flight),
        flight_phases.circling_mixed(flight=flight),
    )

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": expected_basic_flight_json(flight),
        "near_flights": [],
        "comments": [],
        "contest_legs": {"classic": [], "triangle": []},
        "phases": [],
        "performance": {
            "circling": [
                {
                    "circlingDirection": "total",
                    "duration": 14472,
                    "altDiff": 19543.0,
                    "vario": 1.35046987285793,
                    "fraction": 37.0,
                    "count": 78,
                },
                {
                    "circlingDirection": "left",
                    "duration": 3776,
                    "altDiff": 5335.0,
                    "vario": 1.41313559322034,
                    "fraction": 26.0,
                    "count": 17,
                },
                {
                    "circlingDirection": "right",
                    "duration": 7900,
                    "altDiff": 11344.0,
                    "vario": 1.43607594936709,
                    "fraction": 55.0,
                    "count": 54,
                },
                {
                    "circlingDirection": "mixed",
                    "duration": 2796,
                    "altDiff": 2863.0,
                    "vario": 1.02396280400573,
                    "fraction": 19.0,
                    "count": 7,
                },
            ],
            "cruise": {
                "duration": 24312,
                "altDiff": -20647.0,
                "distance": 837677.0,
                "vario": -0.849292530437643,
                "speed": 34.4552944491395,
                "glideRate": 40.5694071410054,
                "fraction": 63.0,
                "count": 79,
            },
        },
    }


def test_phases(db_session, client):
    flight = flights.one(
        igc_file=igcs.simple(owner=users.john()),
        takeoff_time=datetime(2016, 5, 4, 8, 12, 46),
    )
    add_fixtures(
        db_session,
        flight,
        flight_phases.example1(flight=flight),
        flight_phases.example2(flight=flight),
    )

    expected_flight = expected_basic_flight_json(flight)
    expected_flight["takeoffTime"] = "2016-05-04T08:12:46+00:00"

    res = client.get("/flights/{id}?extended".format(id=flight.id))
    assert res.status_code == 200
    assert res.json == {
        "flight": expected_flight,
        "near_flights": [],
        "comments": [],
        "contest_legs": {"classic": [], "triangle": []},
        "phases": [
            {
                "circlingDirection": "right",
                "type": "circling",
                "secondsOfDay": 64446,
                "startTime": "2016-05-04T17:54:06+00:00",
                "duration": 300,
                "altDiff": 417.0,
                "distance": 7028.0,
                "vario": 1.39000000000002,
                "speed": 23.4293014168156,
                "glideRate": -16.8556125300829,
            },
            {
                "circlingDirection": None,
                "type": "cruise",
                "secondsOfDay": 64746,
                "startTime": "2016-05-04T17:59:06+00:00",
                "duration": 44,
                "altDiff": -93.0,
                "distance": 977.0,
                "vario": -2.11363636363637,
                "speed": 22.2232648999519,
                "glideRate": 10.5142328558912,
            },
        ],
        "performance": {"circling": [], "cruise": {}},
    }


def test_missing(db_session, client):
    res = client.get("/flights/10000000")
    assert res.status_code == 404
    assert res.json == {
        "message": "Sorry, there is no such record (10000000) in our database."
    }


def test_unauthenticated_access_on_private_flight(db_session, client):
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}".format(id=flight.id))
    assert res.status_code == 404
    assert res.json == {}


def test_unfriendly_user_access_on_private_flight(db_session, client):
    jane = users.jane()
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight, jane)

    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 404
    assert res.json == {}


def test_igc_owner_access_on_private_flight(db_session, client):
    john = users.john()
    flight = flights.one(
        pilot=None,
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=john),
    )
    add_fixtures(db_session, flight, john)

    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(john))
    assert res.status_code == 200
    assert "flight" in res.json


def test_pilot_access_on_private_flight(db_session, client):
    jane = users.jane()
    flight = flights.one(
        pilot=jane,
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight, jane)

    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert "flight" in res.json


def test_manager_access_on_private_flight(db_session, client):
    jane = users.jane(admin=True)
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.PRIVATE,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight, jane)

    res = client.get("/flights/{id}".format(id=flight.id), headers=auth_for(jane))
    assert res.status_code == 200
    assert "flight" in res.json


def test_unauthenticated_access_on_link_only_flight(db_session, client):
    flight = flights.one(
        privacy_level=Flight.PrivacyLevel.LINK_ONLY,
        igc_file=igcs.simple(owner=users.john()),
    )
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}".format(id=flight.id))
    assert res.status_code == 200
    assert "flight" in res.json


def test_flight_json_missing_igc_file(db_session, client, files_folder):
    """GET /flights/<id>/json returns 404 when IGC file is missing on disk.

    Regression test for #2659: missing IGC file crashed the Gunicorn worker
    with SIGSEGV in xcsoar.so instead of returning a clean HTTP 404.
    """
    john = users.john()
    flight = flights.one(igc_file=igcs.simple(owner=john))
    add_fixtures(db_session, flight)

    res = client.get("/flights/{id}/json".format(id=flight.id))
    assert res.status_code == 404
