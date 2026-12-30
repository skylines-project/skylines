"""Regression tests for #2638: xcsoar.Flight.reduce() segfault on degenerate inputs.

API-level tests that verify empty and single-fix tracking tracks are handled
gracefully without crashing the worker.
"""
from datetime import datetime

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

from tests.data import add_fixtures, users, live_fix


def test_empty_tracking_fixes_returns_404(db_session, client):
    """A pilot with no tracking fixes returns 404, not crash."""
    utcnow = datetime(year=2020, month=12, day=20, hour=20)
    john = users.john()
    add_fixtures(db_session, john)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow
        res = client.get("/live/{id}/json".format(id=john.id))

    assert res.status_code == 404


def test_single_tracking_fix_returns_404(db_session, client):
    """A pilot with one tracking fix returns 404, not crash.

    xcsoar.Flight.reduce() with 0 fixes crashes (SIGSEGV).
    Guard: return None when len(fp) < 2.
    """
    utcnow = datetime(year=2020, month=12, day=20, hour=20)
    john = users.john()
    fix = live_fix.create(john, utcnow, 10, 20)
    add_fixtures(db_session, john, fix)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow
        res = client.get("/live/{id}/json".format(id=john.id))

    assert res.status_code == 404


def test_multiple_pilots_with_empty_tracks_excluded(db_session, client):
    """Pilots with empty tracks are excluded from multi-pilot view."""
    utcnow = datetime(year=2020, month=12, day=20, hour=20)

    john = users.john()
    jane = users.jane()
    add_fixtures(db_session, john, jane)

    with patch("skylines.model.tracking.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow
        res = client.get("/live/{john},{jane}".format(john=john.id, jane=jane.id))

    assert res.status_code == 200
    json = res.json
    assert json[u"flights"] == []
    assert len(json[u"pilots"]) == 2
