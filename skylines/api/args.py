from flask import abort
from marshmallow import ValidationError
from webargs import fields

from skylines.model import Location

pagination_args = {
    "page": fields.Integer(missing=1, location="query", validate=lambda val: val > 0),
    "per_page": fields.Integer(
        missing=30, location="query", validate=lambda val: 0 < val <= 100
    ),
}


def parse_pagination(args):
    # Timeline and notifications default to 50 items when per_page is omitted.
    page = args.get("page", type=int, default=1)
    per_page = args.get("per_page", type=int, default=50)

    try:
        page = pagination_args["page"].deserialize(page)
        per_page = pagination_args["per_page"].deserialize(per_page)
    except ValidationError:
        abort(400)

    return page, per_page


def parse_location(args):
    try:
        latitude = float(args["lat"])
        longitude = float(args["lon"])
        return Location(latitude=latitude, longitude=longitude)

    except (KeyError, ValueError):
        abort(400)
