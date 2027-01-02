# -*- coding: utf-8 -*-

from unittest.mock import patch

from skylines.model import Elevation


def test_elevation_get_returns_none_when_disabled(db_session, app):
    """Elevation.get() returns None immediately when ELEVATIONS_ENABLED=False."""
    app.config["ELEVATIONS_ENABLED"] = False

    with patch("skylines.model.elevation.db") as db_mock:
        result = Elevation.get(None)
        assert result is None
        # Verify no database query was made
        db_mock.session.query.assert_not_called()


def test_elevation_get_disabled_by_default_config(db_session, app):
    """ELEVATIONS_ENABLED defaults to True in the default config."""
    from config.default import ELEVATIONS_ENABLED

    assert ELEVATIONS_ENABLED is True
