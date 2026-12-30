# -*- coding: utf-8 -*-

from datetime import date, datetime

import pytest

from skylines.model import Flight
from tests.data import (
    add_fixtures,
    aircraft_models,
    airports,
    clubs,
    flights,
    igcs,
    users,
)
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


def flight_row(
    flight,
    pilot_html,
    distance_km=None,
    aircraft_html=u"",
    airport_html=u"",
    host=u"localhost",
):
    distance = u"{0} km".format(distance_km) if distance_km is not None else u""
    return (
        u"<tr>"
        u'<td class="col-date" title="{takeoff}-{landing}">{date}</td>'
        u'<td class="col-pilot">{pilot}</td>'
        u'<td class="col-distance">{distance}</td>'
        u'<td class="col-airport">{airport}</td>'
        u'<td class="col-aircraft" title="{title}">{aircraft}</td>'
        u'<td class="col-link"><a href="//{host}/flights/{flight_id}/">Details</a></td>'
        u"</tr>"
    ).format(
        takeoff=flight.takeoff_time.strftime("%H:%M"),
        landing=flight.landing_time.strftime("%H:%M"),
        date=flight.date_local.strftime("%d.%m.%Y"),
        pilot=pilot_html,
        distance=distance,
        airport=airport_html,
        title=html_escape(flight.registration),
        aircraft=aircraft_html,
        host=host,
        flight_id=flight.id,
    )


def pilot_link(user, host=u"localhost"):
    return u'<a href="//{0}/users/{1}/">{2}</a>'.format(host, user.id, user.name)


def airport_link(airport, host=u"localhost"):
    return u'<a href="//{0}/flights/airport/{1}">{2}</a>'.format(
        host, airport.id, html_escape(airport.name)
    )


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


def test_flights_js_links_use_request_host(client, db_session):
    host = u"widget.example.org"
    john = users.john()
    jane = users.jane()
    airport = airports.meiersberg()
    flight = flights.one(
        igc_file=igcs.simple(owner=john),
        pilot=john,
        co_pilot=jane,
        takeoff_airport=airport,
        registration=u"D-HOST",
        date_local=date(2020, 7, 1),
        takeoff_time=datetime(2020, 7, 1, 10, 0, 0),
        landing_time=datetime(2020, 7, 1, 12, 0, 0),
        olc_classic_distance=150000,
    )
    add_fixtures(db_session, john, jane, airport, flight)

    response = client.get(
        "/widgets/v1.0/flights.js",
        query_string={"limit": 10},
        base_url="http://widget.example.org",
    )
    assert response.status_code == 200

    header = EMPTY_TABLE[: -len("</table>")]
    rows = flight_row(
        flight,
        pilot_link(john, host=host) + "<br/>" + pilot_link(jane, host=host),
        distance_km=150,
        airport_html=airport_link(airport, host=host),
        host=host,
    )
    assert response.get_data(as_text=True) == wrap_js(
        "onFlightsLoaded", header + rows + "</table>"
    )


@pytest.mark.parametrize(
    "distance_m,distance_km",
    [
        (100500, 101),
        (100499, 100),
    ],
)
def test_flights_js_rounds_distance_half_up(
    client, db_session, distance_m, distance_km
):
    """Jinja true-divides metres, then 2.7 round() sends 100500 m to 101 km."""
    john = users.john()
    flight = flights.one(
        igc_file=igcs.simple(owner=john),
        pilot=john,
        registration=u"D-ROUND",
        date_local=date(2020, 9, 1),
        takeoff_time=datetime(2020, 9, 1, 10, 0, 0),
        landing_time=datetime(2020, 9, 1, 12, 0, 0),
        olc_classic_distance=distance_m,
    )
    add_fixtures(db_session, john, flight)

    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": 10})
    assert response.status_code == 200

    header = EMPTY_TABLE[: -len("</table>")]
    rows = flight_row(
        flight,
        pilot_link(john),
        distance_km=distance_km,
    )
    assert response.get_data(as_text=True) == wrap_js(
        "onFlightsLoaded", header + rows + "</table>"
    )


def test_flights_js_uses_igc_registration_when_flight_has_none(client, db_session):
    john = users.john()
    flight = flights.one(
        igc_file=igcs.simple(owner=john, registration=u"D-4449"),
        pilot=john,
        registration=None,
        date_local=date(2020, 10, 1),
        takeoff_time=datetime(2020, 10, 1, 10, 0, 0),
        landing_time=datetime(2020, 10, 1, 12, 0, 0),
        olc_classic_distance=80000,
    )
    add_fixtures(db_session, john, flight)

    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": 10})
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert u'title="D-4449"' in body
    assert u'title="None"' not in body


def test_flights_js_empty_tooltip_when_no_registration(client, db_session):
    john = users.john()
    flight = flights.one(
        igc_file=igcs.simple(owner=john, registration=None),
        pilot=john,
        registration=None,
        date_local=date(2020, 10, 2),
        takeoff_time=datetime(2020, 10, 2, 10, 0, 0),
        landing_time=datetime(2020, 10, 2, 12, 0, 0),
        olc_classic_distance=80000,
    )
    add_fixtures(db_session, john, flight)

    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": 10})
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert u'title=""' in body
    assert u'title="None"' not in body


def test_flights_js_shows_model_and_igc_owner(client, db_session):
    """flight.model and igc_file.owner render as names, not repr text"""
    owner = users.john(first_name=u"Jürgen", last_name=u"Müller")
    model = aircraft_models.hornet(name=u"ASW 27 Ä")
    flight = flights.one(
        igc_file=igcs.simple(owner=owner),
        pilot=None,
        model=model,
        registration=u"D-Ä123",
        date_local=date(2020, 8, 1),
        takeoff_time=datetime(2020, 8, 1, 10, 0, 0),
        landing_time=datetime(2020, 8, 1, 12, 0, 0),
        olc_classic_distance=120000,
    )
    add_fixtures(db_session, owner, model, flight)

    response = client.get("/widgets/v1.0/flights.js", query_string={"limit": 10})
    assert response.status_code == 200

    header = EMPTY_TABLE[: -len("</table>")]
    rows = flight_row(
        flight,
        u"[Jürgen Müller]",
        distance_km=120,
        aircraft_html=u"ASW 27 Ä",
    )
    assert response.get_data(as_text=True) == wrap_js(
        "onFlightsLoaded", header + rows + "</table>"
    )
