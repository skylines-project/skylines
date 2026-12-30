from __future__ import print_function

import click

import io
import re
import shutil
import os.path

import requests
from aerofiles.openair import LowLevelReader
from aerofiles.openair import Reader
from flask import current_app
from geoalchemy2.shape import from_shape
from shapely.geometry import Polygon
from shapely.geometry import polygon
from sqlalchemy.sql.expression import case
from sqlalchemy import func
from skylines.database import db
from skylines.model import Airspace
from skylines.lib.geo import FEET_PER_METER

airspace_re = re.compile(r"^([^#]{1}.*?)\s+(openair|sua)\s+(https?://.*|file://.*)")
airspace_blacklist_re = re.compile(r"^([^#]{1}.*?)\s+(.*)")

msl_re = re.compile(r"^(\d+)\s*(f|ft|m)?\s*([a]?msl|asl|alt)")
msld_re = re.compile(r"^(\d+)\s*(f|ft|m)?$")
flightlevel_re = re.compile(r"^fl\s?(\d+)$")
agl_re = re.compile(r"^(\d+)\s*(f|ft|m)?\s*(agl|gnd|asfc|sfc)")
std_re = re.compile(r"^(\d+)\s*(f|ft)?\s*std$")
unl_re = re.compile(r"^unl")
notam_re = re.compile(r"^notam")

airspace_openair_class = [
    ("R", "RESTRICT"),
    ("Q", "DANGER"),
    ("P", "PROHIBITED"),
    ("CTR", "CTR"),
    ("A", "CLASSA"),
    ("B", "CLASSB"),
    ("C", "CLASSC"),
    ("D", "CLASSD"),
    ("GP", "NOGLIDER"),
    ("W", "WAVE"),
    ("E", "CLASSE"),
    ("F", "CLASSF"),
    ("TMZ", "TMZ"),
    ("G", "CLASSG"),
    ("RMZ", "RMZ"),
]

airspace_openair_ay = {
    "CTR": "CTR",
    "P": "PROHIBITED",
    "R": "RESTRICT",
    "TRA": "RESTRICT",
    "TSA": "RESTRICT",
    "Q": "DANGER",
    "WARNING": "DANGER",
    "ALERT": "DANGER",
    "MTA": "DANGER",
    "TMZ": "TMZ",
    "RMZ": "RMZ",
    "MATZ": "MATZ",
    "GSEC": "WAVE",
}


class OpenAirLowLevelReader(LowLevelReader):
    """Accept OpenAIP v2 records that aerofiles 1.0.0 does not know."""

    def handle_AY_record(self, value):
        return {"type": "AY", "value": value}

    def handle_AF_record(self, value):
        return {"type": "AF", "value": value}

    def handle_AG_record(self, value):
        return {"type": "AG", "value": value}

    def handle_AA_record(self, value):
        return {"type": "AA", "value": value}

    def handle_AX_record(self, value):
        return {"type": "AX", "value": value}

    def next(self):
        # After a bad line aerofiles resets, then AN starts a record with no
        # class. Skip until the next AC so that leftover is not stored.
        skip_until_ac = False
        for result, error in LowLevelReader.next(self):
            if error:
                skip_until_ac = True
                yield result, error
                continue

            if skip_until_ac:
                if result["type"] != "AC":
                    continue
                skip_until_ac = False

            yield result, error


class OpenAirReader(Reader):
    def __init__(self, fp):
        self.reader = OpenAirLowLevelReader(fp)

    def handle_line(self, line, state):
        line_type = line["type"]

        if line_type == "AY":
            state.record["ay"] = line["value"]
        elif line_type in ("AF", "AG", "AA", "AX"):
            return
        else:
            Reader.handle_line(self, line, state)


def format_feet(value):
    # Python 2 prints 2500 m as 8202.09975; Python 3 would add extra digits.
    return "{0:.12g}".format(value)


class AirspaceCommand(object):
    """ Download and import airspace files for the mapserver """

    def run(self, airspace_list, airspace_blacklist, country, url, filetype, debug):
        # the lines in airspace_list contain the following:
        # de openair http://www.daec.de/download/ASDF.txt # for openair files

        self.blacklist = {}
        if airspace_blacklist:
            self.import_blacklist(airspace_blacklist)

        if url and len(country) == 1 and filetype:
            self.import_airspace(url, country[0], filetype, debug)
        else:
            failed = []
            with open(airspace_list, "r") as f:

                for line in f:
                    match = airspace_re.match(line)

                    if not match:
                        continue

                    country_code = match.group(1).strip()
                    file_type = match.group(2).strip()
                    url = match.group(3).strip()

                    if debug:
                        print(
                            "Found {} with filetype {} and URL {}".format(
                                country_code, file_type, url
                            )
                        )

                    if country and country_code.lower() not in country:
                        continue

                    try:
                        self.import_airspace(url, country_code, file_type, debug)
                    except click.ClickException as e:
                        click.echo("Error: {}".format(e.format_message()), err=True)
                        failed.append(country_code)

            if failed:
                raise click.ClickException(
                    "Airspace import failed for: {0}".format(", ".join(failed))
                )

    def import_blacklist(self, blacklist_file):
        # import airspace blacklist to remove unwanted airspaces (e.g. borderlines)
        # each line contains the country code and the airspace name to remove
        # see provided file for example

        with io.open(blacklist_file, "r", encoding="utf-8") as f:
            for line in f:
                match = airspace_blacklist_re.match(line)
                if not match:
                    continue

                country_code = match.group(1).strip()
                name = match.group(2).strip()

                if country_code == "" or name == "":
                    continue

                if country_code not in self.blacklist:
                    self.blacklist[country_code] = list()

                self.blacklist[country_code].append(name)

    def import_airspace(self, url, country_code, file_type, debug):
        country_code = country_code.lower()

        filename = os.path.join(
            current_app.config["SKYLINES_TEMPORARY_DIR"],
            country_code,
            country_code + "." + file_type,
        )

        downloaded = url.startswith("http://") or url.startswith("https://")
        try:
            if downloaded:
                print("\nDownloading " + url)
                try:
                    filename = self.download_file(filename, url)
                except Exception as e:
                    raise click.ClickException(
                        "Could not download {0} for country {1}: {2}".format(
                            url, country_code, e
                        )
                    )
            elif url.startswith("file://"):
                filename = url[7:]

            if file_type != "openair":
                raise click.ClickException(
                    "Unsupported airspace filetype {0} for country {1}".format(
                        file_type, country_code
                    )
                )

            airspaces, unreadable = self.import_openair(filename, country_code, debug)

            if not airspaces:
                raise click.ClickException(
                    "Could not read airspace file {0} for country {1}".format(
                        filename, country_code
                    )
                )

            self.remove_country(country_code)
            db.session.add_all(airspaces)
            db.session.commit()
            print(
                "added {0} features for country {1}, {2} could not be read".format(
                    len(airspaces), country_code, unreadable
                )
            )
        except Exception:
            db.session.rollback()
            raise
        finally:
            if downloaded:
                shutil.rmtree(os.path.dirname(filename), ignore_errors=True)

    def import_openair(self, filename, country_code, debug):
        print("reading " + filename)
        country_blacklist = self.blacklist.get(country_code, [])
        airspaces = []
        unreadable = 0
        saw_airspace = False

        try:
            with io.open(filename, "r", encoding="utf-8-sig") as fp:
                for record, error in OpenAirReader(fp):
                    if error:
                        saw_airspace = True
                        unreadable += 1
                        lineno = getattr(error, "lineno", None)
                        if lineno:
                            click.echo(
                                "Could not read airspace at line {0}: {1}".format(
                                    lineno, error
                                ),
                                err=True,
                            )
                        else:
                            click.echo(
                                "Could not read airspace: {0}".format(error), err=True
                            )
                        continue

                    if not record or record.get("type") != "airspace":
                        continue

                    saw_airspace = True
                    name = (record.get("name") or "").strip()

                    if name in country_blacklist:
                        click.echo(u"{0} is in blacklist".format(name))
                        continue

                    if debug:
                        click.echo(u"Adding {0}".format(name))

                    unsupported = None
                    points = []
                    for element in record.get("elements") or []:
                        element_type = element.get("type")
                        if element_type in ("arc", "circle", "airway"):
                            unsupported = element_type
                            break
                        if element_type == "point":
                            lat, lon = element["location"]
                            points.append((lon, lat))

                    if unsupported:
                        unreadable += 1
                        click.echo(
                            u"{0} contains an {1} and was skipped".format(
                                name, unsupported
                            ),
                            err=True,
                        )
                        continue

                    if len(points) < 3:
                        unreadable += 1
                        click.echo(
                            u"{0} is not a polygon (maybe not enough points?)".format(
                                name
                            ),
                            err=True,
                        )
                        continue

                    airspace_class = self.parse_airspace_class(
                        record.get("ay"), record.get("class")
                    )

                    airspace = self.add_airspace(
                        country_code,
                        airspace_class,
                        name,
                        record.get("floor") or "",
                        record.get("ceiling") or "",
                        Polygon(points),
                    )

                    if not airspace:
                        continue

                    airspaces.append(airspace)
        except (IOError, UnicodeDecodeError) as e:
            raise click.ClickException(
                "Could not read airspace file {0} for country {1}: {2}".format(
                    filename, country_code, e
                )
            )

        if not saw_airspace:
            raise click.ClickException(
                "Could not read airspace file {0} for country {1}".format(
                    filename, country_code
                )
            )

        return airspaces, unreadable

    def remove_country(self, country_code):
        print("removing all entries for country_code " + country_code)
        query = db.session.query(Airspace).filter(Airspace.country_code == country_code)
        query.delete(synchronize_session=False)

    def download_file(self, path, url):
        # Create data folder if necessary
        if not os.path.exists(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))

        # Download the current file. Certificate checks stay on.
        with requests.get(url, stream=True, timeout=30) as response:
            response.raise_for_status()
            with open(path, "wb") as handle:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        handle.write(chunk)

        # Check if download succeeded
        if not os.path.exists(path):
            raise RuntimeError("File not found at {}".format(path))

        # Return path to the file
        return path

    def parse_airspace_class(self, ay, airspace_class):
        if ay:
            mapped = airspace_openair_ay.get(ay.strip().upper())
            if mapped:
                return mapped

        if airspace_class:
            return self.parse_airspace_class_openair(airspace_class.strip())

        return "OTHER"

    def parse_airspace_class_openair(self, airspace_class):
        for airspace in airspace_openair_class:
            if re.search("^" + airspace[0] + "$", airspace_class):
                return airspace[1]

        return "OTHER"

    def add_airspace(self, country_code, airspace_class, name, base, top, geom):
        # orient polygon clockwise
        geom = polygon.orient(geom, sign=-1)

        if not airspace_class:
            click.echo(u"{0} has no airspace class".format(name))
            return None

        base = self.normalise_height(base, name)
        top = self.normalise_height(top, name)

        flightlevel_re = re.compile(r"^FL (\d+)$")
        match = flightlevel_re.match(base)
        if match and int(match.group(1)) >= 200:
            click.echo(
                u"{0} has it's base above FL 200 and is therefore disregarded".format(
                    name
                )
            )
            return None

        airspace = Airspace()
        airspace.country_code = country_code
        airspace.airspace_class = airspace_class
        airspace.name = name
        airspace.base = base
        airspace.top = top

        # Check geometry type, disregard everything except POLYGON
        if geom.geom_type != "Polygon":
            click.echo(
                u"{0} is not a polygon (it's a {1})".format(name, geom.geom_type)
            )
            return None

        wkb = from_shape(geom, srid=4326)

        # Try to fix invalid (self-intersecting) geometries
        valid_dump = (func.ST_Dump(func.ST_MakeValid(wkb))).geom
        valid_query = (
            db.session.query(func.ST_SetSRID(valid_dump, 4326))
            .order_by(func.ST_Area(valid_dump).desc())
            .first()
        )

        if not valid_query:
            click.echo(u"Error importing {0}".format(name))
            print("Could not validate geometry")
            return None
        else:
            wkb = valid_query[0]

        geom_type = db.session.query(func.ST_GeometryType(wkb)).first()[0]

        if geom_type != "ST_Polygon":
            click.echo(u"{0} got some errors makeing it valid...".format(name))
            return None

        tolerance = 0.0000001

        def simplify(x):
            return func.ST_SimplifyPreserveTopology(x, tolerance)

        airspace.the_geom = case(
            [
                (func.ST_IsValid(wkb), wkb),
                (func.ST_IsValid(simplify(wkb)), simplify(wkb)),
            ],
            else_=None,
        )

        return airspace

    def normalise_height(self, height, name):
        height = height.lower().strip()

        # is it GND or SFC?
        if re.search("^(ground|gnd|sfc|msl)$", height):
            return "GND"

        # is it a flightlevel?
        match = flightlevel_re.match(height)
        if match:
            return "FL {0}".format(int(match.group(1)))

        # is it a standard-pressure height in feet?
        match = std_re.match(height)
        if match:
            return "FL {0}".format(int(match.group(1)) // 100)

        # is it AGL?
        match = agl_re.match(height)
        if match and match.group(2) == "m":
            return "{0} AGL".format(format_feet(int(match.group(1)) * FEET_PER_METER))
        elif match:
            return "{0} AGL".format(int(match.group(1)))

        # is it MSL?
        match = msl_re.match(height)
        if match and match.group(2) == "m":
            return "{0} MSL".format(format_feet(int(match.group(1)) * FEET_PER_METER))
        elif match:
            return "{0} MSL".format(int(match.group(1)))

        # is it MSL without the msl moniker?
        match = msld_re.match(height)
        if match and match.group(2) == "m":
            return "{0} MSL".format(format_feet(int(match.group(1)) * FEET_PER_METER))
        elif match:
            return "{0} MSL".format(int(match.group(1)))

        # is it unlimited?
        match = unl_re.match(height)
        if match:
            return "FL 999"

        # is it notam limited?
        match = notam_re.match(height)
        if match:
            return "NOTAM"

        click.echo(u"{0} has unknown height format: '{1}'".format(name, height))
        return height


airspace_command = click.Command(
    "airspace",
    callback=AirspaceCommand().run,
    help=AirspaceCommand.__doc__,
    params=[
        click.Argument(["airspace_list"], required=False),
        click.Argument(["airspace_blacklist"], required=False),
        click.Option(
            ["--country"],
            multiple=True,
            help="Update only the airspace of this country.",
        ),
        click.Option(
            ["--url"],
            help="Import single airspace file from file/url. "
            "You need to specify a country and the filetype "
            "when using this option.",
        ),
        click.Option(["--filetype"], help="Choose 'openair'."),
        click.Option(["--debug"], is_flag=True, help="Be more verbose"),
    ],
)
