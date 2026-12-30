# -*- coding: utf-8 -*-
from __future__ import absolute_import, unicode_literals

from skylines.lib.waypoints.cup import parse_cup


HEADER_2018 = "name,code,country,lat,lon,elev,style,rwdir,rwlen,freq,desc\n"
HEADER_2022 = "name,code,country,lat,lon,elev,style,rwdir,rwlen,rwwidth,freq,desc\n"


def _quote(value):
    return '"{0}"'.format(value.replace('"', '""'))


def _row(
    name="Airfield",
    code="EDKA",
    country="DE",
    lat="5030.000N",
    lon="00730.000E",
    elev="100m",
    style=2,
    rwdir="",
    rwlen="",
    rwwidth=None,
    freq="",
    desc="",
):
    fields = [name, code, country, lat, lon, elev, str(style), rwdir, rwlen]
    if rwwidth is not None:
        fields.append(rwwidth)
    fields.extend((freq, desc))
    return ",".join([_quote(fields[0])] + fields[1:-1] + [_quote(fields[-1])]) + "\n"


def _write(tmpdir, content, header=HEADER_2018, name="national.cup"):
    path = str(tmpdir.join(name))
    with open(path, "wb") as handle:
        handle.write((header + content).encode("utf-8"))
    return path


def _parse(tmpdir, content, country="DE", header=HEADER_2018):
    return parse_cup(_write(tmpdir, content, header), country)
