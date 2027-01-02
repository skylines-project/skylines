# -*- coding: utf-8 -*-

import json

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch
from datetime import datetime, timedelta

import pytest

from tests.data import add_fixtures, users, live_fix


def test_get_latest_default_max_age(db_session, client):
    """The default max_age is 6 hours"""
    utcnow = datetime(year=2020, month=12, day=20, hour=12)

    # Only the latest_fix should be returned
    john = users.john()
    fix = live_fix.create(john, utcnow - timedelta(hours=2), 10, 20)
    latest_fix = live_fix.create(john, utcnow - timedelta(minutes=5), 11, 21)

    # Fix older than 6h should not be returned
    jane = users.jane()
    old_fix = live_fix.create(jane, utcnow - timedelta(hours=7), 12, 22)

    add_fixtures(db_session, john, fix, latest_fix, jane, old_fix)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        res = client.get("/tracking/latest.json")

        assert res.status_code == 200
        assert res.json == {
            "fixes": [
                {
                    "airspeed": 10,
                    "altitude": 100,
                    "ground_speed": 10,
                    "location": "POINT(11.0 21.0)",
                    "pilot": {"id": john.id, "name": "John Doe"},
                    "time": "2020-12-20T11:55:00Z",
                    "track": 0,
                    "vario": 0,
                }
            ]
        }


def test_get_latest_uses_tracking_callsign(db_session, client):
    utcnow = datetime(year=2020, month=12, day=20, hour=12)
    john = users.john(tracking_callsign="TH")
    latest_fix = live_fix.create(john, utcnow - timedelta(minutes=5), 11, 21)
    add_fixtures(db_session, john, latest_fix)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow
        res = client.get("/tracking/latest.json")

    assert res.status_code == 200
    assert res.json["fixes"][0]["pilot"]["name"] == "TH"


def test_get_latest_jsonp_callback(db_session, client):
    """JSONP wraps the JSON body and keeps non-ASCII pilot names intact"""
    utcnow = datetime(year=2020, month=12, day=20, hour=12)
    john = users.john(first_name="Jürgen", last_name="Müller")
    fix = live_fix.create(john, utcnow - timedelta(minutes=5), 11, 21)
    add_fixtures(db_session, john, fix)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow
        res = client.get("/tracking/latest.json", query_string={"callback": "foo"})

    assert res.status_code == 200
    assert res.mimetype == "application/javascript"

    body = res.get_data(as_text=True)
    assert body.startswith("foo(")
    assert body.endswith(")")

    payload = json.loads(body[len("foo(") : -1])
    assert payload == {
        "fixes": [
            {
                "airspeed": 10,
                "altitude": 100,
                "ground_speed": 10,
                "location": "POINT(11.0 21.0)",
                "pilot": {"id": john.id, "name": "Jürgen Müller"},
                "time": "2020-12-20T11:55:00Z",
                "track": 0,
                "vario": 0,
            }
        ]
    }


@pytest.mark.parametrize(
    "callback",
    [
        "alert(document.cookie)",
        "foo;alert(1)",
        "foo')",
        'foo";alert(1);//',
        "foo bar",
        "foo-bar",
        "<script>",
        "foo';alert(1);//",
        "foo[0]",
        "foo{bar}",
        # Prototype pollution / Function constructor access:
        "constructor.constructor",
        "constructor",
        "foo.constructor",
        "__proto__",
        "foo.__proto__",
        "prototype",
        "foo.prototype",
        # Trailing newline bypass (regex $ anchor matches before \n):
        "foo\n",
        "foo\r\n",
        # Empty dot-segments:
        "foo..bar",
        ".foo",
        "foo.",
    ],
)
def test_get_latest_jsonp_rejects_malicious_callback(db_session, client, callback):
    """callback parameter is validated to prevent script injection"""
    res = client.get("/tracking/latest.json", query_string={"callback": callback})
    assert res.status_code == 400


@pytest.mark.parametrize(
    "callback",
    [
        "foo",
        "myCb",
        "my.callback",
        "my_callback",
        "my$callback",
        "jQuery123456789",
        "app.controllers.flights",
    ],
)
def test_get_latest_jsonp_accepts_valid_callback(db_session, client, callback):
    """Valid JSONP callback names are accepted"""
    res = client.get("/tracking/latest.json", query_string={"callback": callback})
    assert res.status_code == 200
    assert res.mimetype == "application/javascript"
    assert res.get_data(as_text=True).startswith(callback + "(")
