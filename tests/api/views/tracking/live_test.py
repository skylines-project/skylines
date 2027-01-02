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
    fixes = []
    for age_hour in range(14, 0, -1):
        time = utcnow - timedelta(hours=age_hour)
        fixes.append(live_fix.create(john, time, 10, 20))

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{id}/json".format(id=john.id))

        assert res.status_code == 200
        json = res.json

        assert json == {
            "barogram_h": "eE???????????",
            "barogram_t": "_gw@_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F_`F",
            "elevations": "????????????",
            "enl": "",
            "geoid": 26.504,
            "points": "_gayB_c`|@??????????????????????",
            "sfid": john.id,
        }

        expected_fixes = list(
            filter(lambda f: f.time >= utcnow - timedelta(hours=12), fixes)
        )
        assert decode_time(json["barogram_t"]) == get_fixes_times_seconds(
            expected_fixes
        )


def test_get_live_filter_by_last_update(db_session, client):
    utcnow = datetime(year=2020, month=12, day=20, hour=20)
    last_update = 50000
    start_time = datetime(year=2020, month=12, day=20) + timedelta(seconds=last_update)

    john = users.john()
    fixes = []
    for age_hour in range(14, 0, -1):
        time = utcnow - timedelta(hours=age_hour)
        fixes.append(live_fix.create(john, time, 10, 20))

    add_fixtures(db_session, john, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get(
            "/live/{id}/json?last_update={last_update}".format(
                id=john.id, last_update=last_update
            )
        )

        assert res.status_code == 200
        json = res.json

        print(decode_time(json["barogram_t"]))
        print(get_fixes_times_seconds(fixes))

        assert json == {
            "barogram_h": "eE?????",
            "barogram_t": "_maB_`F_`F_`F_`F_`F",
            "elevations": "??????",
            "enl": "",
            "geoid": 26.504,
            "points": "_gayB_c`|@??????????",
            "sfid": john.id,
        }

        expected_fixes = list(filter(lambda f: f.time >= start_time, fixes))
        assert decode_time(json["barogram_t"]) == get_fixes_times_seconds(
            expected_fixes
        )


def test_last_update_equal_to_last_point_returns_200(db_session, client):
    """A poll with last_update at the last point keeps the live trace.

    When no newer fix has arrived, the incremental path is only the linking
    fix. That is still a live trace, so the JSON endpoint must return 200
    with the usual payload keys. Unknown pilots and pilots with no live
    trace still 404.
    """
    utcnow = datetime(year=2020, month=12, day=20, hour=20)

    john = users.john()
    jane = users.jane()
    fixes = []
    for age_hour in range(5, 0, -1):
        time = utcnow - timedelta(hours=age_hour)
        fixes.append(live_fix.create(john, time, 10 + age_hour * 0.01, 20))

    add_fixtures(db_session, john, jane, *fixes)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/live/{id}/json".format(id=john.id))
        assert res.status_code == 200
        last_update = decode_time(res.json["barogram_t"])[-1]

        res = client.get(
            "/live/{id}/json?last_update={last_update}".format(
                id=john.id, last_update=last_update
            )
        )
        assert res.status_code == 200
        json = res.json
        assert json["sfid"] == john.id
        assert set(json) == {
            "points",
            "barogram_t",
            "barogram_h",
            "elevations",
            "enl",
            "geoid",
            "sfid",
        }
        # Frontend ignores updates with fewer than two decoded points.
        assert len(decode_time(json["barogram_t"])) < 2

        unknown = client.get(
            "/live/999999/json?last_update={last_update}".format(
                last_update=last_update
            )
        )
        assert unknown.status_code == 404

        no_trace = client.get(
            "/live/{id}/json?last_update={last_update}".format(
                id=jane.id, last_update=last_update
            )
        )
        assert no_trace.status_code == 404
