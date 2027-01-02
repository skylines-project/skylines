import os

from flask import Blueprint, abort, current_app, send_from_directory

from skylines.lib.files import InvalidPathError, safe_filename_to_path
from skylines.model import IGCFile

files_blueprint = Blueprint("files", "skylines")


@files_blueprint.route("/files/<path:filename>")
def index(filename):
    try:
        path = safe_filename_to_path(filename)
    except InvalidPathError:
        abort(404)

    # Frontend has no OAuth; private IGCs download via /api/flights/<id>/igc.
    igc_file = IGCFile.query(filename=os.path.basename(path)).first()
    if igc_file is not None and not any(
        flight.is_viewable(None) for flight in igc_file.flights
    ):
        abort(404)

    return send_from_directory(
        current_app.config["SKYLINES_FILES_PATH"], os.path.basename(path)
    )
