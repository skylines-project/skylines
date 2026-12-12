import os

from flask import Blueprint

from skylines import __version__
from skylines.api.json import jsonify

version_blueprint = Blueprint("version", "skylines")


@version_blueprint.route("/version")
def version():
    git_sha = os.environ.get("SKYLINES_GIT_SHA") or None
    return jsonify(version=__version__, git_sha=git_sha)
