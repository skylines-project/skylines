import os

from flask import Blueprint

from skylines import __version__
from skylines.api.json import jsonify

version_blueprint = Blueprint("version", "skylines")


def get_running_version():
    """Return the public app version.

    Prefers ``SKYLINES_VERSION`` baked in at Docker build time so the
    footer never shows a stale hardcoded string. Falls back to
    ``skylines.__version__``, then ``"dev"``.
    """
    return os.environ.get("SKYLINES_VERSION") or __version__ or "dev"


@version_blueprint.route("/version")
def version():
    git_sha = os.environ.get("SKYLINES_GIT_SHA") or None
    return jsonify(version=get_running_version(), git_sha=git_sha)
