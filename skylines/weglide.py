# -*- coding: utf-8 -*-

import logging
import requests

from skylines.database import db
from skylines.lib.files import open_file
from skylines.model import IGCFile

log = logging.getLogger(__name__)


def upload(igc_file_id, weglide_user_id, weglide_birthday):
    log.info(
        "Uploading IGC file %s to WeGlide for user %s…",
        igc_file_id,
        weglide_user_id,
    )

    igc_file = db.session.query(IGCFile).get(igc_file_id)
    if not igc_file:
        log.warning(
            "IGC file (%s) upload failed because it can not be found in the database",
            igc_file_id,
        )
        return False

    try:
        with open_file(igc_file.filename) as f:
            data = {"user_id": weglide_user_id, "date_of_birth": weglide_birthday}
            files = {"file": (igc_file.filename, f)}

            response = requests.post(
                "https://api.weglide.org/v1/igcfile",
                data=data,
                files=files,
                timeout=30,
            )

            igc_file.weglide_status = response.status_code
            try:
                igc_file.weglide_data = response.json()
            except ValueError:
                pass

            db.session.commit()

            if 200 <= response.status_code < 300:
                log.info("%s: WeGlide IGC file upload successful", igc_file)
            else:
                log.warning(
                    "%s: WeGlide IGC file upload failed (HTTP %d)",
                    igc_file,
                    response.status_code,
                )

            return True

    except requests.exceptions.RequestException:
        log.warning("%s: WeGlide IGC file upload failed", igc_file, exc_info=True)

    except Exception:
        log.exception("%s: WeGlide IGC file upload failed", igc_file)

    igc_file.weglide_status = 2
    db.session.commit()
