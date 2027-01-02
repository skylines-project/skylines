try:
    from unittest.mock import patch
except ImportError:
    from mock import patch
from pytest_voluptuous import S, Partial
from voluptuous.validators import ExactSequence, Datetime, Match
from werkzeug.datastructures import MultiDict

from skylines.worker import tasks

from tests.api import auth_for
from tests.data import users, igcs


def test_upload(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(
        pilotId=john.id,
        pilotName="test",
        files=(igcs.simple_path,),
    )

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 200
    assert res.json == S(
        {
            "club_members": list,
            "aircraft_models": list,
            "results": ExactSequence(
                [
                    {
                        "status": 0,
                        "flight": {
                            "pilotName": None,
                            "takeoffAirport": None,
                            "registration": "LY-KDR",
                            "speed": 30.63035019455253,
                            "id": int,
                            "privacyLevel": 2,
                            "takeoffTime": "2011-06-18T09:11:23+00:00",
                            "score": 9.073321994774085,
                            "scoreEndTime": "2011-06-18T09:15:40+00:00",
                            "copilot": None,
                            "timeCreated": Datetime("%Y-%m-%dT%H:%M:%S.%f+00:00"),
                            "scoreStartTime": "2011-06-18T09:11:23+00:00",
                            "club": None,
                            "scoreDate": "2011-06-18T09:11:23",
                            "landingTime": "2011-06-18T09:15:40+00:00",
                            "rawScore": 9.073321994774085,
                            "copilotName": None,
                            "pilot": {
                                "id": john.id,
                                "name": john.name,
                            },
                            "distance": 7872,
                            "igcFile": {
                                "date": "2011-06-18",
                                "model": "ASK13",
                                "registration": "LY-KDR",
                                "competitionId": None,
                                "filename": Match(r"simple(_\d+)?.igc"),
                                "weglideStatus": None,
                                "weglideData": None,
                            },
                            "landingAirport": None,
                            "triangleDistance": 4003,
                            "model": None,
                            "competitionId": None,
                        },
                        "name": Match(r".*simple.igc"),
                        "trace": {
                            "barogram_h": "yGAK@?????????????????????????????????????D@??A@EGCGIEKOGOQMIKQUWKOMOISIGe@c@USEKIMECKI[]_@a@YQIWQk@",
                            "igc_end_time": "2011-06-18T09:15:40+00:00",
                            "enl": "??????????????????????????????????????????????????????????????????????????????????????????????",
                            "elevations_h": "n}@?????????????????????????????????????????????????????????????????????????????????????????????",
                            "igc_start_time": "2011-06-18T09:07:49+00:00",
                            "barogram_t": "ie_AIIIIIIIIIIIIIIKIIIIKIKIIIIIIIIIIIIIIIKIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIMIIIIIIIIIIIIIIIIIIIIII",
                        },
                        "airspaces": ExactSequence([]),
                    }
                ]
            ),
        }
    )


def test_upload_zips(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(
        pilotId="",
        pilotName="Johnny Dee",
        files=(igcs.zip_path,),
    )

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 200
    assert res.json == S(
        {
            "club_members": list,
            "aircraft_models": list,
            "results": ExactSequence(
                [
                    {
                        "status": 0,
                        "flight": Partial(
                            {
                                "club": None,
                                "copilot": None,
                                "copilotName": None,
                                "distance": 171246,
                                "igcFile": dict,
                                "pilot": None,
                                "pilotName": "Johnny Dee",
                            }
                        ),
                        "name": "foo/2018-04-14-fla-6ng-01.igc",
                        "trace": dict,
                        "airspaces": [],
                    },
                    {
                        "status": 2,
                        "flight": None,
                        "name": "__MACOSX/foo/._2018-04-14-fla-6ng-01.igc",
                        "trace": None,
                        "airspaces": None,
                    },
                    {
                        "status": 0,
                        "flight": Partial(
                            {
                                "club": None,
                                "copilot": None,
                                "copilotName": None,
                                "distance": 195040,
                                "igcFile": dict,
                                "pilot": None,
                                "pilotName": "Johnny Dee",
                            }
                        ),
                        "name": "792xaaa1.igc",
                        "trace": dict,
                        "airspaces": [],
                    },
                    {
                        "status": 2,
                        "flight": None,
                        "name": "__MACOSX/._792xaaa1.igc",
                        "trace": None,
                        "airspaces": None,
                    },
                ]
            ),
        }
    )


def test_upload_multiple(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = MultiDict()
    data.add("pilotName", "JD   ")
    data.add("files", (igcs.simple_path,))
    data.add("files", (igcs.hornet_path,))

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 200
    assert res.json == S(
        {
            "club_members": [],
            "aircraft_models": [],
            "results": ExactSequence(
                [
                    {
                        "status": 0,
                        "flight": Partial(
                            {
                                "club": None,
                                "copilot": None,
                                "copilotName": None,
                                "distance": 7872,
                                "igcFile": dict,
                                "pilot": None,
                                "pilotName": "JD",
                            }
                        ),
                        "name": Match(r".*simple\.igc"),
                        "trace": dict,
                        "airspaces": [],
                    },
                    {
                        "status": 0,
                        "flight": Partial(
                            {
                                "club": None,
                                "copilot": None,
                                "copilotName": None,
                                "distance": 171246,
                                "igcFile": dict,
                                "pilot": None,
                                "pilotName": "JD",
                            }
                        ),
                        "name": Match(r".*2018-04-14-fla-6ng-01\.igc"),
                        "trace": dict,
                        "airspaces": [],
                    },
                ]
            ),
        }
    )


def test_upload_duplicate_file(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(pilotId=john.id, files=(igcs.simple_path,))

    first = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert first.status_code == 200
    assert first.json["results"][0]["status"] == 0
    first_flight_id = first.json["results"][0]["flight"]["id"]

    second = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert second.status_code == 200
    assert second.json["results"][0]["status"] == 1
    assert second.json["results"][0]["flight"]["id"] == first_flight_id
    assert second.json["results"][0]["trace"] is None
    assert second.json["results"][0]["airspaces"] is None


def test_invalid_pilot_id(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(pilotId="abc", files=(igcs.simple_path,))

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 422
    assert res.json == {
        "error": "validation-failed",
        "fields": {"pilotId": ["Not a valid integer."]},
    }


def test_unknown_pilot_id(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(pilotId=42, files=(igcs.simple_path,))

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 422
    assert res.json == {"error": "unknown-pilot"}


def test_missing_pilot_fields(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(files=(igcs.simple_path,))

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 422
    assert res.json == {
        "error": "validation-failed",
        "fields": {"_schema": ["Either pilotName or pilotId must be set"]},
    }


def test_upload_with_weglide(db_session, client):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    data = dict(
        pilotId=john.id,
        weglideUserId="123",
        weglideBirthday="2020-01-07",
        files=(igcs.simple_path,),
    )

    with patch.object(tasks.upload_to_weglide, "delay", return_value=None) as mock:
        res = client.post("/flights/upload", headers=auth_for(john), data=data)

    mock.assert_called_once()
    assert len(mock.call_args.args) == 3
    assert mock.call_args.args[1] == 123
    assert mock.call_args.args[2] == "2020-01-07"

    assert res.status_code == 200
    assert res.json == S(
        {
            "club_members": list,
            "aircraft_models": list,
            "results": ExactSequence(
                [
                    {
                        "status": 0,
                        "flight": Partial(
                            {
                                "club": None,
                                "copilot": None,
                                "copilotName": None,
                                "distance": 7872,
                                "igcFile": Partial(
                                    {
                                        "weglideStatus": 1,
                                        "weglideData": None,
                                    }
                                ),
                                "pilotName": None,
                                "pilot": {
                                    "id": john.id,
                                    "name": john.name,
                                },
                            }
                        ),
                        "name": Match(r".*simple.igc"),
                        "trace": dict,
                        "airspaces": [],
                    }
                ]
            ),
        }
    )


def test_upload_exceeds_max_content_length(db_session, client, monkeypatch):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    # Shrink the limit so any real upload exceeds it
    monkeypatch.setitem(client.application.config, "MAX_CONTENT_LENGTH", 1)

    data = dict(
        pilotId=john.id,
        pilotName="test",
        files=(igcs.simple_path,),
    )

    res = client.post("/flights/upload", headers=auth_for(john), data=data)
    assert res.status_code == 413
    assert res.is_json
    assert "message" in res.json
