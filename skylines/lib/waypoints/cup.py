# -*- coding: utf-8 -*-
from __future__ import absolute_import, unicode_literals

import csv
import io
import math
import re
import sys
import warnings

from .waypoint import Waypoint


MAX_CUP_BYTES = 16 * 1024 * 1024
AIRFIELD_STYLES = frozenset((2, 4, 5))
KNOWN_STYLES = frozenset(range(22))


class CupParseError(ValueError):
    pass


def _field(row, index):
    return row[index].strip() if len(row) > index else ""


def _warn(line_number, message):
    warnings.warn("CUP line {0}: {1}".format(line_number, message), UserWarning)


def normalized_name(value):
    return " ".join(value.split()).lower()


def location_key(name, latitude, longitude):
    return (
        normalized_name(name),
        round(float(latitude), 6),
        round(float(longitude), 6),
    )


def identity_key(country_code, short_name, name, latitude, longitude):
    if short_name:
        return ("code", country_code, short_name.upper())
    return ("name_location", country_code) + location_key(name, latitude, longitude)


def _coordinate(value, line_number, latitude):
    pattern = (
        r"^(\d{2})(\d{2}\.\d{3})([NS])$"
        if latitude
        else r"^(\d{3})(\d{2}\.\d{3})([EW])$"
    )
    match = re.match(pattern, value)
    if match is None:
        raise CupParseError(
            "line {0}: invalid coordinate {1!r}".format(line_number, value)
        )

    degrees = int(match.group(1))
    minutes = float(match.group(2))
    hemisphere = match.group(3)
    limit = 90 if latitude else 180
    if minutes >= 60 or degrees > limit or (degrees == limit and minutes):
        raise CupParseError(
            "line {0}: coordinate out of range {1!r}".format(line_number, value)
        )

    result = degrees + minutes / 60.0
    return -result if hemisphere in ("S", "W") else result


def _altitude(value, line_number):
    if not value:
        return None
    match = re.match(r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))(m|M|ft|FT)$", value)
    if match is None:
        _warn(line_number, "invalid elevation {0!r}; using NULL".format(value))
        return None
    altitude = float(match.group(1))
    if math.isnan(altitude) or math.isinf(altitude):
        _warn(line_number, "invalid elevation {0!r}; using NULL".format(value))
        return None
    return altitude * 0.3048 if match.group(2).lower() == "ft" else altitude


def _distance(value, line_number, field_name):
    if not value:
        return None
    match = re.match(r"^(\d+(?:\.\d*)?|\.\d+)(ml|ML|nm|NM|ft|FT|m|M)$", value)
    if match is None:
        _warn(line_number, "invalid {0} {1!r}; using NULL".format(field_name, value))
        return None

    factor = {
        "ml": 1609.344,
        "nm": 1852.0,
        "ft": 0.3048,
        "m": 1.0,
    }[match.group(2).lower()]
    distance = float(match.group(1)) * factor
    if not 0 < distance <= 30000:
        _warn(
            line_number, "{0} out of range {1!r}; using NULL".format(field_name, value)
        )
        return None
    return distance


def _runway_direction(value, line_number):
    if not value:
        return None
    if not re.match(r"^\d+$", value) or int(value) > 360:
        _warn(line_number, "invalid runway direction {0!r}; using NULL".format(value))
        return None
    direction = int(value)
    return 0 if direction == 360 else direction


def _frequency(value, line_number):
    if not value:
        return None
    try:
        frequency = float(value)
    except ValueError:
        frequency = None
    if frequency is None or math.isnan(frequency) or math.isinf(frequency):
        _warn(line_number, "invalid frequency {0!r}; using NULL".format(value))
        return None

    khz = int(round(frequency * 1000))
    if not (118000 <= khz < 137000 and khz % 5 == 0 and khz % 25 != 20):
        _warn(line_number, "invalid frequency {0!r}; using NULL".format(value))
        return None
    return khz / 1000.0


def _style(value, line_number):
    if not re.match(r"^\d+$", value):
        raise CupParseError("line {0}: invalid style {1!r}".format(line_number, value))
    style = int(value)
    if style not in KNOWN_STYLES:
        raise CupParseError("line {0}: unknown style {1}".format(line_number, style))
    return style


def _csv_rows(data):
    handle = io.BytesIO(data)
    if sys.version_info[0] < 3:
        reader = csv.reader(handle, strict=True)
        try:
            for row in reader:
                yield [field.decode("utf-8") for field in row], reader.line_num
        except (csv.Error, UnicodeDecodeError) as error:
            raise CupParseError(
                "invalid CSV at line {0}: {1}".format(reader.line_num, error)
            )
    else:
        text = io.TextIOWrapper(handle, encoding="utf-8", newline="")
        reader = csv.reader(text, strict=True)
        try:
            for row in reader:
                yield row, reader.line_num
        except (csv.Error, UnicodeDecodeError) as error:
            raise CupParseError(
                "invalid CSV at line {0}: {1}".format(reader.line_num, error)
            )


def _header(row, line_number):
    expected = ("name", "code", "country", "lat", "lon", "elev", "style")
    for index, name in enumerate(expected):
        if _field(row, index).lower() != name:
            raise CupParseError("line {0}: invalid CUP header".format(line_number))
    if _field(row, 7).lower() not in ("rwdir", "rwydir") or _field(
        row, 8
    ).lower() not in ("rwlen", "rwylen"):
        raise CupParseError("line {0}: invalid runway header".format(line_number))

    if _field(row, 9).lower() == "rwwidth":
        frequency, description = 10, 11
    elif _field(row, 9).lower() == "freq":
        frequency, description = 9, 10
    else:
        raise CupParseError("line {0}: invalid frequency header".format(line_number))
    if (
        _field(row, frequency).lower() != "freq"
        or _field(row, description).lower() != "desc"
    ):
        raise CupParseError(
            "line {0}: invalid optional-field header".format(line_number)
        )
    return frequency, description


def _parse_rows(rows, country_code):
    waypoints = set()
    result = []
    frequency_index, description_index = 9, 10
    first = True

    for row, line_number in rows:
        if not row or not any(field.strip() for field in row):
            continue
        if len(row) == 1 and row[0].strip().lower() == "-----related tasks-----":
            break
        if row[0].lstrip().startswith("*"):
            continue
        if first:
            first = False
            if len(row) > 3 and _field(row, 3).lower() == "lat":
                frequency_index, description_index = _header(row, line_number)
                continue

        if len(row) > 14:
            raise CupParseError("line {0}: too many CUP fields".format(line_number))
        if len(row) <= 6:
            raise CupParseError(
                "line {0}: missing required CUP fields".format(line_number)
            )

        name = _field(row, 0)
        code = _field(row, 1).upper()
        row_country = _field(row, 2).upper()
        style = _style(_field(row, 6), line_number)
        if not name:
            raise CupParseError("line {0}: missing waypoint name".format(line_number))
        if row_country and row_country != country_code:
            raise CupParseError(
                "line {0}: country {1} does not match {2}".format(
                    line_number, row_country, country_code
                )
            )
        if style not in AIRFIELD_STYLES:
            continue
        if _field(row, description_index).lower().startswith("hotspot"):
            continue

        waypoint = Waypoint()
        waypoint.name = name
        waypoint.short_name = code or None
        waypoint.icao = code if re.match(r"^[A-Z]{4}$", code) else None
        waypoint.country_code = country_code
        waypoint.latitude = _coordinate(_field(row, 3), line_number, True)
        waypoint.longitude = _coordinate(_field(row, 4), line_number, False)
        waypoint.altitude = _altitude(_field(row, 5), line_number)
        waypoint.type = "airport"
        waypoint.surface = None
        waypoint.runway_dir = _runway_direction(_field(row, 7), line_number)
        runway_len = _distance(_field(row, 8), line_number, "runway length")
        waypoint.runway_len = int(runway_len + 0.5) if runway_len is not None else None
        waypoint.freq = _frequency(_field(row, frequency_index), line_number)

        key = identity_key(
            waypoint.country_code,
            waypoint.short_name,
            waypoint.name,
            waypoint.latitude,
            waypoint.longitude,
        )
        if key in waypoints:
            raise CupParseError(
                "line {0}: duplicate airfield identity".format(line_number)
            )
        waypoints.add(key)
        result.append(waypoint)

    return result


def parse_cup(path, country_code):
    if not country_code or not re.match(r"^[A-Z]{2}$", country_code.upper()):
        raise CupParseError("invalid country code {0!r}".format(country_code))
    country_code = country_code.upper()

    with open(path, "rb") as handle:
        data = handle.read(MAX_CUP_BYTES + 1)
    if len(data) > MAX_CUP_BYTES:
        raise CupParseError("CUP file exceeds {0} bytes".format(MAX_CUP_BYTES))
    return _parse_rows(_csv_rows(data), country_code)
