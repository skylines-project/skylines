"""Record upload_to_weglide Celery task behaviour (HTTP mocked).

The weglide.upload() unit tests in tests/weglide/upload_test.py already cover
failure modes; this file only records the Celery task entry point and request
shape, including non-ASCII response text.
"""
from __future__ import absolute_import

try:
    from unittest.mock import Mock, patch
except ImportError:
    from mock import Mock, patch

from skylines.model import IGCFile
from skylines.worker import tasks
from tests.data import igcs
from tests.worker.conftest import add_recorded_flight


def test_upload_to_weglide_sends_request_and_stores_response(
    db_session, files_folder, john
):
    flight = add_recorded_flight(
        db_session,
        john,
        igcs.simple_path,
        filename="simple.igc",
        md5="ebc87aa50aec6a6667e1c9251a68a90e",
    )
    igc_file = flight.igc_file
    igc_file.weglide_status = 1
    db_session.commit()

    with open(igcs.simple_path, "rb") as expected_file:
        expected_contents = expected_file.read()

    response = [
        {
            u"id": 42,
            u"user": {u"id": 123, u"name": u"J\xf6hn D\xf6e"},
            u"igc_file": {
                u"id": 999,
                u"file": u"123/igcfiles/f\xfcr.igc",
            },
        }
    ]

    sent = {}

    def capture_post(*args, **kwargs):
        # Read while the open file from weglide.upload is still passed in.
        files_arg = kwargs.get("files") or {}
        filename, handle = files_arg["file"]
        sent["filename"] = filename
        sent["contents"] = handle.read()
        mock_response = Mock()
        mock_response.status_code = 201
        mock_response.json = Mock(return_value=response)
        return mock_response

    with patch("requests.post", side_effect=capture_post) as mock_post:
        tasks.upload_to_weglide.run(igc_file.id, "123", "2020-01-07")

    mock_post.assert_called_once()
    # mock 3.x exposes .args/.kwargs on both Python 2.7 and 3.
    assert mock_post.call_args.args == ("https://api.weglide.org/v1/igcfile",)
    assert mock_post.call_args.kwargs.get("data") == {
        "user_id": "123",
        "date_of_birth": "2020-01-07",
    }
    assert sent["filename"] == igc_file.filename
    assert sent["contents"] == expected_contents

    db_session.expire_all()
    igc_file = db_session.query(IGCFile).get(igc_file.id)
    assert igc_file.weglide_status == 201
    assert igc_file.weglide_data == response
    assert igc_file.weglide_data[0][u"user"][u"name"] == u"J\xf6hn D\xf6e"
