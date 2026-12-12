"""Tests for upload.py UTC handling"""
from __future__ import absolute_import


def test_future_flight_check_uses_utcnow():
    """Future-flight rejection should compare against UTC, not local time

    The fix changes `datetime.now()` to `datetime.utcnow()` to ensure consistent
    behavior regardless of server timezone.
    """
    # Read the source file directly to verify the fix
    import os

    upload_path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "..",
        "..",
        "skylines",
        "api",
        "views",
        "upload.py",
    )
    upload_path = os.path.abspath(upload_path)

    with open(upload_path, "r") as f:
        source = f.read()

    # The fix: datetime.utcnow() should be used for future-flight check
    assert (
        "landing_time > datetime.utcnow()" in source
    ), "Future-flight check should use datetime.utcnow()"

    # Verify datetime.now() is NOT used in the future-flight comparison
    assert (
        "landing_time > datetime.now()" not in source
    ), "Future-flight check should not use datetime.now()"


def test_upload_status_flight_in_future_exists():
    """UploadStatus.FLIGHT_IN_FUTURE should exist for future-flight rejection"""
    from skylines.api.views.upload import UploadStatus

    assert hasattr(UploadStatus, "FLIGHT_IN_FUTURE")
    assert UploadStatus.FLIGHT_IN_FUTURE == 5
