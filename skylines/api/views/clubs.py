from flask import Blueprint, request
from sqlalchemy import func

from skylines.api.json import jsonify
from skylines.database import db
from skylines.api.oauth import oauth
from skylines.lib.dbutil import get_requested_record
from skylines.model import Club, User
from skylines.model.notification import create_club_join_event

from skylines.schemas import ClubSchema, ValidationError

clubs_blueprint = Blueprint("clubs", "skylines")


@clubs_blueprint.route("/clubs", strict_slashes=False)
def _list():
    clubs = Club.query().order_by(func.lower(Club.name))

    name_filter = request.args.get("name")
    if name_filter:
        clubs = clubs.filter_by(name=name_filter)

    return jsonify(clubs=ClubSchema(only=("id", "name")).dump(clubs, many=True).data)


@clubs_blueprint.route("/clubs/<club_id>", strict_slashes=False)
@oauth.optional()
def read(club_id):
    current_user = User.get(request.user_id) if request.user_id else None

    club = get_requested_record(Club, club_id)

    json = ClubSchema().dump(club).data
    json["isWritable"] = club.is_writable(current_user) or False

    return jsonify(json)


@clubs_blueprint.route("/clubs", methods=["PUT"])
@oauth.required()
def create_club():
    current_user = User.get(request.user_id)
    if not current_user:
        return jsonify(error="invalid-token"), 401

    json = request.get_json()
    if json is None:
        return jsonify(error="invalid-request"), 400

    try:
        data = ClubSchema(only=("name",)).load(json).data
    except ValidationError as e:
        return jsonify(error="validation-failed", fields=e.messages), 422

    if Club.exists(name=data.get("name")):
        return jsonify(error="duplicate-club-name"), 422

    if _must_transfer_club(current_user):
        return jsonify(error="owner-must-transfer"), 422

    # create the new club
    club = Club(**data)
    club.owner_id = current_user.id
    db.session.add(club)
    db.session.flush()

    # assign the user to the new club
    current_user.club = club

    # create the "user joined club" event
    create_club_join_event(club.id, current_user)

    db.session.commit()

    return jsonify(id=club.id)


@clubs_blueprint.route("/clubs/<club_id>", methods=["POST"], strict_slashes=False)
@oauth.required()
def update(club_id):
    current_user = User.get(request.user_id)
    if not current_user:
        return jsonify(error="invalid-token"), 401

    club = get_requested_record(Club, club_id)
    if not club.is_writable(current_user):
        return jsonify(error="forbidden"), 403

    json = request.get_json()
    if json is None:
        return jsonify(error="invalid-request"), 400

    try:
        data = ClubSchema(partial=True).load(json).data
    except ValidationError as e:
        return jsonify(error="validation-failed", fields=e.messages), 422

    if "owner_id" in data:
        owner = User.get(data.get("owner_id"))
        if owner is None or owner.club_id != club.id:
            return jsonify(error="owner-must-be-member"), 422

    if "name" in data:
        name = data.get("name")

        if name != club.name and Club.exists(name=name):
            return jsonify(error="duplicate-club-name"), 422

        club.name = name

    if "website" in data:
        club.website = data.get("website")

    if "owner_id" in data:
        club.owner_id = owner.id

    db.session.commit()

    return jsonify()


@clubs_blueprint.route(
    "/clubs/<club_id>/members/<user_id>", methods=["DELETE"], strict_slashes=False
)
@oauth.required()
def remove_member(club_id, user_id):
    current_user = User.get(request.user_id)
    if not current_user:
        return jsonify(error="invalid-token"), 401

    club = get_requested_record(Club, club_id)
    if not club.is_writable(current_user):
        return jsonify(error="forbidden"), 403

    user = get_requested_record(User, user_id)
    if user.club_id != club.id:
        return jsonify(), 404

    if club.owner_id == user.id:
        return jsonify(error="owner-must-transfer"), 422

    user.club_id = None
    db.session.commit()

    return jsonify()


@clubs_blueprint.route("/clubs/<club_id>", methods=["DELETE"], strict_slashes=False)
@oauth.required()
def delete_club(club_id):
    current_user = User.get(request.user_id)
    if not current_user:
        return jsonify(error="invalid-token"), 401

    club = get_requested_record(Club, club_id)
    if not club.is_writable(current_user):
        return jsonify(error="forbidden"), 403

    db.session.delete(club)
    db.session.commit()

    return jsonify()


def _must_transfer_club(user):
    if user.club_id is None:
        return False

    club = Club.get(user.club_id)
    return club is not None and club.owner_id == user.id
