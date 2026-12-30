# -*- coding: utf-8 -*-
"""Tiny WELT2000 fixed-width line builders for importer tests."""

from __future__ import absolute_import


def _ascii(value):
    return value.encode("ascii")


def welt2000_line(short6, name_field34, elev4, lat7, lon8, country2):
    """Build one WELT2000.TXT line as UTF-8/ASCII bytes."""
    short6 = _ascii(short6)
    # Non-ASCII names are UTF-8; pad the encoded bytes to keep fixed width.
    name_field34 = name_field34.encode("utf-8").ljust(34)[:34]
    elev4 = _ascii(elev4)
    lat7 = _ascii(lat7)
    lon8 = _ascii(lon8)
    country2 = _ascii(country2)
    assert len(short6) == 6
    assert len(name_field34) == 34
    assert len(elev4) == 4
    assert len(lat7) == 7
    assert len(lon8) == 8
    assert len(country2) == 2
    return short6 + b" " + name_field34 + elev4 + lat7 + lon8 + country2 + b"\n"


def airport_with_extras(
    short5,
    name16,
    icao,
    surface,
    runway_len_code,
    runway_dir_code,
    freq5,
    elev4,
    lat7,
    lon8,
    country2,
    type_digit="1",
):
    """Airport/glider line with ``*`` extra-data block."""
    name16 = name16.ljust(16)[:16]
    data = (
        icao.ljust(4)[:4] + surface + runway_len_code + runway_dir_code + "  " + freq5
    )
    name_field = (name16 + "*" + data).ljust(34)[:34]
    short = short5.ljust(5)[:5] + type_digit
    return welt2000_line(short, name_field, elev4, lat7, lon8, country2)


def plain_airport(short5, name, elev4, lat7, lon8, country2, type_digit="1"):
    short = short5.ljust(5)[:5] + type_digit
    return welt2000_line(short, name, elev4, lat7, lon8, country2)
