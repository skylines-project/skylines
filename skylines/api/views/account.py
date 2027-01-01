from flask import Blueprint, request

from sqlalchemy.sql.expression import or_

from skylines.api.json import jsonify
from skylines.database import db
from skylines.api.oauth import oauth
from skylines.model import (
    User,
    Flight,
    IGCFile,
    FlightComment,
    Follower,
    TrackingSession,
)
from skylines.schemas import CurrentUserSchema, FlightSchema, UserSchema

account_blueprint = Blueprint("account", "skylines")


@account_blueprint.route("/account", methods=["DELETE"], strict_slashes=False)
@oauth.required()
def delete_account():
    current_user = User.get(request.user_id)

    json = request.get_json()
    if json is None:
        return jsonify(error="invalid-request"), 400

    if "password" not in json:
        return jsonify(error="password-missing"), 400

    if not current_user.validate_password(json["password"]):
        return jsonify(error="wrong-password"), 403

    try:
        current_user.delete()
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify(error="account-deletion-blocked", message=str(e)), 422

    return jsonify()


def _isoformat(dt):
    return dt.isoformat() if dt is not None else None


@account_blueprint.route("/account/export", methods=["GET"], strict_slashes=False)
@oauth.required()
def export_account():
    current_user = User.get(request.user_id)

    flights = (
        Flight.query()
        .join(Flight.igc_file)
        .filter(
            or_(
                Flight.pilot_id == current_user.id,
                Flight.co_pilot_id == current_user.id,
                IGCFile.owner_id == current_user.id,
            )
        )
        .all()
    )

    comments = FlightComment.query(user_id=current_user.id).all()
    sessions = TrackingSession.query(pilot_id=current_user.id).all()
    followers = Follower.query(destination_id=current_user.id).all()
    following = Follower.query(source_id=current_user.id).all()

    user_json = CurrentUserSchema().dump(current_user).data
    user_json["created"] = _isoformat(current_user.created)
    user_json["loginTime"] = _isoformat(current_user.login_time)

    user_schema = UserSchema(only=("id", "name"))

    return jsonify(
        user=user_json,
        flights=FlightSchema().dump(flights, many=True).data,
        comments=[
            dict(
                id=c.id,
                flightId=c.flight_id,
                text=c.text,
                timeCreated=_isoformat(c.time_created),
            )
            for c in comments
        ],
        trackingSessions=[
            dict(
                id=s.id,
                timeCreated=_isoformat(s.time_created),
                timeFinished=_isoformat(s.time_finished),
                ipCreated=str(s.ip_created) if s.ip_created else None,
                ipFinished=str(s.ip_finished) if s.ip_finished else None,
                client=s.client,
                clientVersion=s.client_version,
                device=s.device,
                gpsDevice=s.gps_device,
                aircraftType=s.aircraft_type,
                aircraftModel=s.aircraft_model,
                finishStatus=s.finish_status,
            )
            for s in sessions
        ],
        followers=user_schema.dump([f.source for f in followers], many=True).data,
        following=user_schema.dump([f.destination for f in following], many=True).data,
    )
