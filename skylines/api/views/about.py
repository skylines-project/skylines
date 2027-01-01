import os.path

from flask import Blueprint, current_app

from skylines.api.json import jsonify

about_blueprint = Blueprint("about", "skylines")


@about_blueprint.route("/imprint")
def imprint():
    content = current_app.config.get(
        "SKYLINES_IMPRINT",
        "Please set the `SKYLINES_IMPRINT` variable in the config file.",
    )

    return jsonify(content=content)


@about_blueprint.route("/team")
def skylines_team():
    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "AUTHORS.md"
    )
    with open(path, "rb") as f:
        content = f.read().decode("utf-8")

    return jsonify(content=content)


@about_blueprint.route("/license")
def license():
    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "LICENSE"
    )
    with open(path, "rb") as f:
        content = f.read().decode("utf-8")

    return jsonify(content=content)


@about_blueprint.route("/privacy")
def privacy():
    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "PRIVACY.md"
    )
    with open(path, "rb") as f:
        content = f.read().decode("utf-8")

    return jsonify(content=content)


@about_blueprint.route("/changelog")
def changelog():
    from skylines.lib.changelog import parse_latest_release

    path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "CHANGELOG.md"
    )
    with open(path, "rb") as f:
        content = f.read().decode("utf-8")

    return jsonify(content=content, latest=parse_latest_release(content))
