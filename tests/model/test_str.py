# -*- coding: utf-8 -*-

from skylines.lib.string import to_unicode
from skylines.model import AircraftModel, Airport, Club, TimeZone, User


def test_aircraft_model_text():
    assert to_unicode(AircraftModel(name=u"ASW 27 Ä")) == u"ASW 27 Ä"


def test_airport_text():
    assert to_unicode(Airport(name=u"Köln-Bonn", country_code="DE")) == u"Köln-Bonn"


def test_club_text():
    assert to_unicode(Club(name=u"Segelflugclub Köln")) == u"Segelflugclub Köln"


def test_timezone_text():
    assert to_unicode(TimeZone(tzid=u"Europe/Zürich")) == u"Europe/Zürich"


def test_user_text():
    user = User(
        first_name=u"Jürgen",
        last_name=u"Müller",
        email_address=u"juergen@example.com",
    )
    user.password = u"secret"
    assert to_unicode(user) == u"Jürgen Müller"
