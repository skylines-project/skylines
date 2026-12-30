# -*- coding: utf-8 -*-
from __future__ import absolute_import, print_function, unicode_literals

from datetime import datetime

import click
from sqlalchemy.sql.expression import or_

from skylines.database import db
from skylines.lib.waypoints.cup import location_key, parse_cup
from skylines.model import Airport


class CupImportError(ValueError):
    pass


class CupCommand(object):
    """Import airfields from an XCSoar/OpenAIP national CUP file"""

    def run(self, commit, country, cup_path):
        waypoints = parse_cup(cup_path, country)
        country = country.upper()
        self.current_date = datetime.utcnow()

        try:
            result = self.replace_country(country, waypoints)
            db.session.flush()
            if commit:
                db.session.commit()
            else:
                db.session.rollback()
        except Exception:
            db.session.rollback()
            raise

        print(
            "{0}: {added} added, {updated} updated, {invalidated} invalidated ({1})".format(
                country, "committed" if commit else "dry run", **result
            )
        )
        return result

    def replace_country(self, country, waypoints):
        airports = (
            Airport.query()
            .filter(Airport.country_code == country)
            .filter(
                or_(
                    Airport.valid_until == None, Airport.valid_until > self.current_date
                )
            )
            .order_by(Airport.id)
            .all()
        )
        by_code, by_location = self._indexes(airports)
        seen = set()
        result = {"added": 0, "updated": 0, "invalidated": 0}

        for waypoint in waypoints:
            airport = self._find_airport(waypoint, by_code, by_location)
            if airport is not None and airport in seen:
                raise CupImportError(
                    "multiple CUP rows match airport {0}".format(airport.id)
                )

            if airport is None:
                airport = Airport()
                db.session.add(airport)
                result["added"] += 1
            else:
                result["updated"] += 1

            self.update_airport(airport, waypoint)
            seen.add(airport)

        for airport in airports:
            if airport not in seen:
                airport.valid_until = self.current_date
                result["invalidated"] += 1

        return result

    def _indexes(self, airports):
        by_code = {}
        by_location = {}
        for airport in airports:
            if airport.short_name:
                by_code.setdefault(airport.short_name.upper(), []).append(airport)
            if airport.location is not None:
                key = location_key(
                    airport.name,
                    airport.location.latitude,
                    airport.location.longitude,
                )
                by_location.setdefault(key, []).append(airport)
        return by_code, by_location

    def _find_airport(self, waypoint, by_code, by_location):
        candidates = []
        if waypoint.short_name:
            candidates = by_code.get(waypoint.short_name.upper(), [])
        if not candidates:
            key = location_key(waypoint.name, waypoint.latitude, waypoint.longitude)
            candidates = by_location.get(key, [])
        if not candidates:
            return None
        if len(candidates) > 1:
            raise CupImportError(
                "ambiguous CUP match for airport ids {0}".format(
                    ", ".join(str(airport.id) for airport in candidates)
                )
            )
        return candidates[0]

    def update_airport(self, airport, waypoint):
        airport.location = waypoint
        airport.altitude = waypoint.altitude
        airport.name = waypoint.name
        airport.short_name = waypoint.short_name
        airport.icao = waypoint.icao
        airport.country_code = waypoint.country_code
        airport.surface = waypoint.surface
        airport.runway_len = waypoint.runway_len
        airport.runway_dir = waypoint.runway_dir
        airport.frequency = waypoint.freq
        airport.type = waypoint.type
        airport.time_modified = self.current_date
        airport.valid_until = None


cup_command = click.Command(
    "cup",
    callback=CupCommand().run,
    help=CupCommand.__doc__,
    params=[
        click.Option(
            ["--commit"],
            is_flag=True,
            help="commit changes. Otherwise the country is rolled back after the dry run",
        ),
        click.Option(
            ["--country"],
            required=True,
            metavar="CC",
            help="ISO 3166 alpha-2 country whose active airports will be replaced",
        ),
        click.Argument(["cup_path"], required=True, metavar="NATIONAL.CUP"),
    ],
)
