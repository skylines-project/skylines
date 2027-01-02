try:
    from unittest.mock import patch
except ImportError:
    from mock import patch
from datetime import datetime, timedelta

from tests.data import add_fixtures, users, live_fix
from tests.api.views.tracking import get_fixes_times_seconds, decode_time


def test_get_live_default_max_age(db_session, client):
    """The default max_age is 12 hours"""
    utcnow = datetime(year=2020, month=12, day=20, hour=20)

    john = users.john()
    john_fixes = []
    for age_hour in range(14, 0, -1):
        time = utcnow - timedelta(hours=age_hour)
        john_fixes.append(live_fix.create(john, time, 10, 20))

    jane = users.jane()
    jane_fixes = []
    for age_hour in range(14, 0, -1):
        time = utcnow - timedelta(hours=age_hour, minutes=30)
        jane_fixes.append(live_fix.create(jane, time, 11, 21))

    add_fixtures(db_session, john, *(john_fixes + jane_fixes))

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{john},{jane}".format(john=john.id, jane=jane.id))

        assert res.status_code == 200
        json = res.json

        assert json == {
            "flights": [
                {
                    "additional": {"color": "#2b56d8", "competition_id": "JD"},
                    "barogram_h": "eE???????????",
                    "barogram_t": "_gw@_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F",
                    "contests": None,
                    "elevations_h": "????????????",
                    "elevations_t": "_gw@_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F",
                    "enl": "",
                    "geoid": 26.504,
                    "points": "_gayB_c`|@??????????????????????",
                    "sfid": john.id,
                },
                {
                    "additional": {"color": "#822bd8", "competition_id": "JD"},
                    "barogram_h": "eE??????????",
                    "barogram_t": "owz@_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F",
                    "contests": None,
                    "elevations_h": "???????????",
                    "elevations_t": "owz@_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F",
                    "enl": "",
                    "geoid": 25.013,
                    "points": "_qd_C_mcbA????????????????????",
                    "sfid": jane.id,
                },
            ],
            "pilots": [
                {
                    "club": None,
                    "color": "#2b56d8",
                    "firstName": "John",
                    "followers": 0,
                    "following": 0,
                    "id": john.id,
                    "lastName": "Doe",
                    "name": "John Doe",
                    "trackingCallsign": None,
                    "trackingDelay": 0,
                },
                {
                    "club": None,
                    "color": "#822bd8",
                    "firstName": "Jane",
                    "followers": 0,
                    "following": 0,
                    "id": jane.id,
                    "lastName": "Doe",
                    "name": "Jane Doe",
                    "trackingCallsign": None,
                    "trackingDelay": 0,
                },
            ],
        }

        expected_fixes = list(
            filter(lambda f: f.time >= utcnow - timedelta(hours=12), john_fixes)
        )
        assert decode_time(json["flights"][0]["barogram_t"]) == get_fixes_times_seconds(
            expected_fixes
        )

        expected_fixes = list(
            filter(lambda f: f.time >= utcnow - timedelta(hours=12), jane_fixes)
        )
        assert decode_time(json["flights"][1]["barogram_t"]) == get_fixes_times_seconds(
            expected_fixes
        )


def test_get_live_skips_missing_users(db_session, client):
    """Unknown user ids are skipped instead of 404ing the whole request"""
    utcnow = datetime(year=2020, month=12, day=20, hour=20)

    john = users.john()
    fixes = [
        live_fix.create(john, utcnow - timedelta(hours=age_hour), 10, 20)
        for age_hour in range(3, 0, -1)
    ]

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{john},999999".format(john=john.id))

        assert res.status_code == 200
        json = res.json

        assert [pilot["id"] for pilot in json["pilots"]] == [john.id]
        assert [flight["sfid"] for flight in json["flights"]] == [john.id]


def test_get_live_all_users_missing(db_session, client):
    """If none of the requested users exist, an empty result is returned"""
    res = client.get("/live/999999,999998")

    assert res.status_code == 200
    assert res.json == {"flights": [], "pilots": []}
