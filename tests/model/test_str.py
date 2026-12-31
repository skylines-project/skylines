# -*- coding: utf-8 -*-

from skylines.model import AircraftModel, Airport, Club, TimeZone, User


def test_aircraft_model_text():
    assert str(AircraftModel(name=u"ASW 27 Ä")) == u"ASW 27 Ä"


def test_airport_text():
    assert str(Airport(name=u"Köln-Bonn", country_code="DE")) == u"Köln-Bonn"


def test_club_text():
    assert str(Club(name=u"Segelflugclub Köln")) == u"Segelflugclub Köln"


def test_timezone_text():
    assert str(TimeZone(tzid=u"Europe/Zürich")) == u"Europe/Zürich"


def test_user_text():
    user = User(
        first_name=u"Jürgen",
        last_name=u"Müller",
        email_address=u"juergen@example.com",
    )
    user.password = u"secret"
    assert str(user) == u"Jürgen Müller"
