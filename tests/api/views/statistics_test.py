# -*- coding: utf-8 -*-
from datetime import datetime, timedelta

from skylines.model import Flight
from tests.data import add_fixtures, flights, igcs, users


def _rankable_flight(owner, md5, distance, takeoff, duration_seconds, **kwargs):
    return flights.one(
        igc_file=igcs.simple(owner=owner, md5=md5),
        date_local=takeoff.date(),
        takeoff_time=takeoff,
        landing_time=takeoff + timedelta(seconds=duration_seconds),
        olc_classic_distance=distance,
        **kwargs
    )


def _year_row(payload, year):
    rows = [row for row in payload["years"] if row["year"] == year]
    assert len(rows) == 1
    return rows[0]


def test_statistics_average_distance_is_integer(db_session, client):
    """Integer division keeps average_distance whole when the mean is not."""
    john = users.john()
    jane = users.jane()

    john_short = _rankable_flight(
        john,
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        100000,
        datetime(2011, 6, 18, 9, 0, 0),
        257,
    )
    john_long = _rankable_flight(
        john,
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        100001,
        datetime(2011, 6, 19, 9, 0, 0),
        258,
    )
    jane_flight = _rankable_flight(
        jane,
        "cccccccccccccccccccccccccccccccc",
        50000,
        datetime(2011, 6, 20, 9, 0, 0),
        300,
    )
    private = _rankable_flight(
        john,
        "dddddddddddddddddddddddddddddddd",
        999999,
        datetime(2011, 6, 21, 9, 0, 0),
        999,
        privacy_level=Flight.PrivacyLevel.PRIVATE,
    )
    other_year = _rankable_flight(
        jane,
        "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
        80000,
        datetime(2012, 7, 1, 10, 0, 0),
        400,
    )

    add_fixtures(
        db_session, john, jane, john_short, john_long, jane_flight, private, other_year
    )

    res = client.get("/statistics")
    assert res.status_code == 200
    assert res.json["name"] is None
    assert res.json["sumPilots"] == 2

    year_2012 = _year_row(res.json, 2012)
    assert year_2012["flights"] == 1
    assert year_2012["distance"] == 80000
    assert year_2012["average_distance"] == 80000
    assert isinstance(year_2012["average_distance"], int)
    assert year_2012["average_duration"] == 400.0

    year_2011 = _year_row(res.json, 2011)
    assert year_2011["flights"] == 3
    assert year_2011["pilots"] == 2
    assert year_2011["distance"] == 250001
    assert year_2011["duration"] == 815.0
    # 250001 / 3 is 83333 on Python 2.7 integer division
    assert year_2011["average_distance"] == 83333
    assert isinstance(year_2011["average_distance"], int)
    assert year_2011["average_duration"] == 815.0 / 3

    pilot = client.get("/statistics/pilot/{0}".format(john.id))
    assert pilot.status_code == 200
    assert pilot.json["name"] == john.name
    assert pilot.json["sumPilots"] == 0
    assert len(pilot.json["years"]) == 1

    john_2011 = pilot.json["years"][0]
    assert john_2011["year"] == 2011
    assert john_2011["flights"] == 2
    assert john_2011["distance"] == 200001
    assert john_2011["duration"] == 515.0
    # 200001 / 2 is 100000 on Python 2.7 integer division
    assert john_2011["average_distance"] == 100000
    assert isinstance(john_2011["average_distance"], int)
    assert john_2011["average_duration"] == 257.5
