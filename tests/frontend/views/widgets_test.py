# -*- coding: utf-8 -*-

from datetime import date, datetime

import pytest

from skylines.model import Flight
from tests.data import add_fixtures, clubs, flights, igcs, users
from tests.frontend.views.helpers import html_error


EMPTY_TABLE = (
    u'<table class=""><tr>'
    u'<th class="col-date">Date</th>'
    u'<th class="col-pilot">Pilot</th>'
    u'<th class="col-distance">Distance</th>'
    u'<th class="col-airport">Airport</th>'
    u'<th class="col-aircraft">Aircraft</th>'
    u'<th class="col-link"></th>'
    u"</tr></table>"
)


def wrap_js(callback, content):
    return u"{0}('{1}');".format(callback, content)


def html_escape(value):
    """Match Jinja2's |e for the characters used in these fixtures."""
    return (
        value.replace(u"&", u"&amp;")
        .replace(u"<", u"&lt;")
        .replace(u">", u"&gt;")
        .replace(u'"', u"&#34;")
        .replace(u"'", u"&#39;")
    )


def flight_row(flight, pilot_html, distance_km=None, aircraft_html=u""):
    distance = u"{0} km".format(distance_km) if distance_km is not None else u""
    return (
        u"<tr>"
        u'<td class="col-date" title="{takeoff}-{landing}">{date}</td>'
        u'<td class="col-pilot">{pilot}</td>'
        u'<td class="col-distance">{distance}</td>'
        u'<td class="col-airport"></td>'
        u'<td class="col-aircraft" title="{title}">{aircraft}</td>'
        u'<td class="col-link"><a href="/flights/{flight_id}/">Details</a></td>'
        u"</tr>"
    ).format(
        takeoff=flight.takeoff_time.strftime("%H:%M"),
        landing=flight.landing_time.strftime("%H:%M"),
        date=flight.date_local.strftime("%d.%m.%Y"),
        pilot=pilot_html,
        distance=distance,
        title=html_escape(flight.registration),
        aircraft=aircraft_html,
        flight_id=flight.id,
    )


def pilot_link(user):
    return u'<a href="/users/{0}/">{1}</a>'.format(user.id, user.name)


@pytest.fixture
def widget_flights(db_session):
    club = clubs.lva(name=u"Segelflugclub Köln")
    john = users.john(first_name=u"Jürgen", last_name=u"Müller", club=club)
    jane = users.jane()

    public_older = flights.one(
        igc_file=igcs.simple(owner=john),
        pilot=john,
        club=club,
        registration=u"HB-1234",
        date_local=date(2020, 6, 1),
        takeoff_time=datetime(2020, 6, 1, 10, 0, 0),
        landing_time=datetime(2020, 6, 1, 12, 0, 0),
        olc_classic_distance=100000,
    )
    public_copilot = flights.one(
        igc_file=igcs.filled(
            owner=jane, md5="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", filename="b.igc"
        ),
        pilot=jane,
        co_pilot=john,
        club=club,
        registration=u'D-Ä<"1',
        date_local=date(2020, 6, 2),
        takeoff_time=datetime(2020, 6, 2, 9, 11, 23),
        landing_time=datetime(2020, 6, 2, 16, 15, 40),
        olc_classic_distance=200000,
    )
    # 100600 m -> 101 km via Jinja (value/1000)|round|int on Python 2.7
    public_same_day_shorter = flights.one(
        igc_file=igcs.simple(
            owner=jane, md5="dddddddddddddddddddddddddddddddd", filename="e.igc"
        ),
        pilot=jane,
        club=club,
        registration=u"D-SHORT",
        date_local=date(2020, 6, 2),
        takeoff_time=datetime(2020, 6, 2, 8, 0, 0),
        landing_time=datetime(2020, 6, 2, 9, 0, 0),
        olc_classic_distance=100600,
    )
    private = flights.one(
        igc_file=igcs.simple(
            owner=john, md5="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", filename="c.igc"
        ),
        pilot=john,
        club=club,
        registration=u"D-PRIV",
        date_local=date(2020, 6, 2),
        olc_classic_distance=50000,
        privacy_level=Flight.PrivacyLevel.PRIVATE,
    )
    link_only = flights.one(
        igc_file=igcs.simple(
            owner=john, md5="cccccccccccccccccccccccccccccccc", filename="d.igc"
        ),
        pilot=john,
        club=club,
        registration=u"D-LINK",
        date_local=date(2020, 6, 2),
        olc_classic_distance=300000,
        privacy_level=Flight.PrivacyLevel.LINK_ONLY,
    )

    add_fixtures(
        db_session,
        club,
        john,
        jane,
        public_older,
        public_copilot,
        public_same_day_shorter,
        private,
        link_only,
    )
    return {
        "club": club,
        "john": john,
        "jane": jane,
        "public_older": public_older,
        "public_copilot": public_copilot,
        "public_same_day_shorter": public_same_day_shorter,
        "private": private,
        "link_only": link_only,
    }


def test_flights_js_empty(client, db_session):
    response = client.get("/widgets/v1.0/flights.js")
    assert response.status_code == 200
    assert response.content_type == "application/javascript; charset=utf-8"
    assert response.get_data(as_text=True) == wrap_js("onFlightsLoaded", EMPTY_TABLE)


def test_flights_js_lists_public_flights_in_order(client, widget_flights):
    data = widget_flights
    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": 10})
    assert response.status_code == 200
    assert response.content_type == "application/javascript; charset=utf-8"

    header = EMPTY_TABLE[: -len("</table>")]
    # Records today's order (date desc, then ascending distance), see #2779.
    rows = "".join(
        [
            flight_row(
                data["public_same_day_shorter"],
                pilot_link(data["jane"]),
                distance_km=101,
            ),
            flight_row(
                data["public_copilot"],
                pilot_link(data["jane"]) + "<br/>" + pilot_link(data["john"]),
                distance_km=200,
                aircraft_html="[Hornet]",
            ),
            flight_row(
                data["public_older"],
                pilot_link(data["john"]),
                distance_km=100,
            ),
        ]
    )
    body = response.get_data(as_text=True)
    assert body == wrap_js("onFlightsLoaded", header + rows + "</table>")
    assert "/flights/{0}/".format(data["private"].id) not in body
    assert "/flights/{0}/".format(data["link_only"].id) not in body


def test_flights_js_custom_callback_and_user_filter(client, widget_flights):
    data = widget_flights
    response = client.get(
        "/widgets/v1.0/flights.js",
        query_string={"user": data["john"].id, "callback": "myCb", "limit": 10},
    )
    assert response.status_code == 200

    header = EMPTY_TABLE[: -len("</table>")]
    rows = "".join(
        [
            flight_row(
                data["public_copilot"],
                pilot_link(data["jane"]) + "<br/>" + pilot_link(data["john"]),
                distance_km=200,
                aircraft_html="[Hornet]",
            ),
            flight_row(
                data["public_older"],
                pilot_link(data["john"]),
                distance_km=100,
            ),
        ]
    )
    assert response.get_data(as_text=True) == wrap_js(
        "myCb", header + rows + "</table>"
    )


def test_flights_js_filters_by_pilot_or_copilot_and_club(client, widget_flights):
    data = widget_flights
    jane_only = client.get(
        "/widgets/v1.0/flights.js",
        query_string={"user": data["jane"].id, "limit": 10},
    )
    header = EMPTY_TABLE[: -len("</table>")]
    jane_rows = "".join(
        [
            flight_row(
                data["public_same_day_shorter"],
                pilot_link(data["jane"]),
                distance_km=101,
            ),
            flight_row(
                data["public_copilot"],
                pilot_link(data["jane"]) + "<br/>" + pilot_link(data["john"]),
                distance_km=200,
                aircraft_html="[Hornet]",
            ),
        ]
    )
    assert jane_only.get_data(as_text=True) == wrap_js(
        "onFlightsLoaded", header + jane_rows + "</table>"
    )

    club_response = client.get(
        "/widgets/v1.0/flights.js",
        query_string={"club": data["club"].id, "limit": 10},
    )
    club_rows = "".join(
        [
            flight_row(
                data["public_same_day_shorter"],
                pilot_link(data["jane"]),
                distance_km=101,
            ),
            flight_row(
                data["public_copilot"],
                pilot_link(data["jane"]) + "<br/>" + pilot_link(data["john"]),
                distance_km=200,
                aircraft_html="[Hornet]",
            ),
            flight_row(
                data["public_older"],
                pilot_link(data["john"]),
                distance_km=100,
            ),
        ]
    )
    assert club_response.get_data(as_text=True) == wrap_js(
        "onFlightsLoaded", header + club_rows + "</table>"
    )
    assert data["club"].name == u"Segelflugclub Köln"
    assert u"Jürgen Müller" in club_response.get_data(as_text=True)


def test_flights_js_limit(client, widget_flights):
    data = widget_flights
    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": 1})
    header = EMPTY_TABLE[: -len("</table>")]
    rows = flight_row(
        data["public_same_day_shorter"],
        pilot_link(data["jane"]),
        distance_km=101,
    )
    assert response.get_data(as_text=True) == wrap_js(
        "onFlightsLoaded", header + rows + "</table>"
    )


@pytest.mark.parametrize("limit", [0, 31])
def test_flights_js_limit_bounds(client, widget_flights, limit):
    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": limit})
    assert response.status_code == 400
    assert response.get_data(as_text=True) == html_error(
        400,
        "Bad Request",
        "The `limit` parameter must be between 1 and 30.",
    )


@pytest.mark.parametrize("params", [{"user": 999999}, {"club": 999999}])
def test_flights_js_unknown_user_or_club(client, widget_flights, params):
    response = client.get("/widgets/v1.0/flights.js", query_string=params)
    assert response.status_code == 404
    assert response.get_data(as_text=True) == html_error(
        404,
        "Not Found",
        "The requested URL was not found on the server. If you entered the "
        "URL manually please check your spelling and try again.",
    )
