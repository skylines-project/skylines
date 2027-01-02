from sqlalchemy.types import Integer
from geoalchemy2.types import Raster

from flask import current_app

from skylines.database import db


class Elevation(db.Model):
    __tablename__ = "elevations"

    rid = db.Column(Integer, autoincrement=True, primary_key=True)
    rast = db.Column(Raster)

    @classmethod
    def get(cls, location):
        """
        Returns the elevation at the given location or None.

        location should be WKBElement or WKTElement.

        Skipped entirely when ELEVATIONS_ENABLED is False (default: True).
        Set to False when the elevations table is empty (e.g. after a
        database migration, before SRTM data is re-imported). PostGIS
        raster functions have ~100-300ms per-call overhead even on empty
        tables, which would otherwise block every tracking fix ingest.
        """
        if not current_app.config.get("ELEVATIONS_ENABLED", True):
            return None

        elevation = cls.rast.ST_Value(location)

        query = (
            db.session.query(elevation.label("elevation"))
            .filter(location.ST_Intersects(cls.rast))
            .filter(elevation != None)
        )

        result = query.first()
        if not result:
            return None

        return result[0]
