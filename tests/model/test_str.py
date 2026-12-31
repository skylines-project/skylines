# -*- coding: utf-8 -*-

from skylines.model import AircraftModel, Airport, Club, TimeZone, User


def test_aircraft_model_text():
    assert str(AircraftModel(name="ASW 27 Ä")) == "ASW 27 Ä"


def test_airport_text():
    assert str(Airport(name="Köln-Bonn", country_code="DE")) == "Köln-Bonn"


def test_club_text():
    assert str(Club(name="Segelflugclub Köln")) == "Segelflugclub Köln"


def test_timezone_text():
    assert str(TimeZone(tzid="Europe/Zürich")) == "Europe/Zürich"


def test_user_text():
    user = User(
        first_name="Jürgen",
        last_name="Müller",
        email_address="juergen@example.com",
    )
    user.password = "secret"
    assert str(user) == "Jürgen Müller"
