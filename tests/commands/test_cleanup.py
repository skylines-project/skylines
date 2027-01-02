"""Tests for the TTL cleanup commands."""

from datetime import datetime, timedelta

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

import pytest

from skylines.model import RefreshToken, TrackingSession, User
from tests.data import add_fixtures, users

# ---------------------------------------------------------------------------
# cleanup tokens
# ---------------------------------------------------------------------------


def test_cleanup_tokens_deletes_expired(db_session, app):
    """Expired refresh tokens are deleted, valid ones preserved."""
    from skylines.commands.cleanup import cleanup_tokens

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    john = users.john()
    add_fixtures(db_session, john)

    expired = RefreshToken(
        user_id=john.id,
        refresh_token="expired-token",
        expires_at=utcnow - timedelta(days=1),
    )
    valid = RefreshToken(
        user_id=john.id,
        refresh_token="valid-token",
        expires_at=utcnow + timedelta(days=30),
    )
    add_fixtures(db_session, expired, valid)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_tokens()

    assert count == 1
    remaining = db_session.query(RefreshToken).all()
    assert len(remaining) == 1
    assert remaining[0].refresh_token == "valid-token"


def test_cleanup_tokens_no_expired(db_session, app):
    """No-op when no tokens are expired."""
    from skylines.commands.cleanup import cleanup_tokens

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    john = users.john()
    add_fixtures(db_session, john)

    valid = RefreshToken(
        user_id=john.id,
        refresh_token="valid-token",
        expires_at=utcnow + timedelta(days=30),
    )
    add_fixtures(db_session, valid)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_tokens()

    assert count == 0
    assert db_session.query(RefreshToken).count() == 1


# ---------------------------------------------------------------------------
# cleanup recovery-keys
# ---------------------------------------------------------------------------


def test_cleanup_recovery_keys_clears_expired(db_session, app):
    """Expired recovery keys are cleared, recent ones preserved."""
    from skylines.commands.cleanup import cleanup_recovery_keys

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["RECOVERY_KEY_TTL_HOURS"] = 24

    john = users.john()
    john.recover_key = "abc123"
    john.recover_time = utcnow - timedelta(hours=25)  # expired
    john.recover_ip = "10.0.0.1"

    jane = users.jane()
    jane.recover_key = "def456"
    jane.recover_time = utcnow - timedelta(hours=1)  # still valid
    jane.recover_ip = "10.0.0.2"

    add_fixtures(db_session, john, jane)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_recovery_keys()

    assert count == 1

    john = db_session.query(User).filter_by(id=john.id).populate_existing().first()
    jane = db_session.query(User).filter_by(id=jane.id).populate_existing().first()

    assert john.recover_key is None
    assert john.recover_time is None
    assert john.recover_ip is None

    assert jane.recover_key == "def456"
    assert jane.recover_time == utcnow - timedelta(hours=1)


def test_cleanup_recovery_keys_ignores_null_keys(db_session, app):
    """Users without recovery keys are not touched."""
    from skylines.commands.cleanup import cleanup_recovery_keys

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    john = users.john()
    add_fixtures(db_session, john)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_recovery_keys()

    assert count == 0


def test_recovery_key_ttl_rejects_invalid(app):
    """recovery_key_ttl() raises ValueError for hours < 1."""
    from skylines.commands.cleanup import recovery_key_ttl

    with app.app_context():
        app.config["RECOVERY_KEY_TTL_HOURS"] = 0
        with pytest.raises(ValueError):
            recovery_key_ttl()

        app.config["RECOVERY_KEY_TTL_HOURS"] = -1
        with pytest.raises(ValueError):
            recovery_key_ttl()

        app.config["RECOVERY_KEY_TTL_HOURS"] = 24
        assert recovery_key_ttl() == timedelta(hours=24)


# ---------------------------------------------------------------------------
# cleanup tracking-sessions
# ---------------------------------------------------------------------------


def test_cleanup_tracking_sessions_deletes_old_finished(db_session, app):
    """Old finished sessions are deleted, recent and active ones preserved."""
    from skylines.commands.cleanup import cleanup_tracking_sessions

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["TRACKING_RETENTION_HOURS"] = 48

    john = users.john()
    add_fixtures(db_session, john)

    # Old finished session (should be deleted)
    old_finished = TrackingSession(
        pilot_id=john.id,
        time_created=utcnow - timedelta(hours=72),
        time_finished=utcnow - timedelta(hours=71),
    )
    # Recent finished session (should be preserved)
    recent_finished = TrackingSession(
        pilot_id=john.id,
        time_created=utcnow - timedelta(hours=1),
        time_finished=utcnow - timedelta(minutes=30),
    )
    # Old but still active (time_finished IS NULL) — should be preserved
    old_active = TrackingSession(
        pilot_id=john.id,
        time_created=utcnow - timedelta(hours=72),
        time_finished=None,
    )

    add_fixtures(db_session, old_finished, recent_finished, old_active)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_tracking_sessions()

    assert count == 1
    remaining = db_session.query(TrackingSession).all()
    assert len(remaining) == 2
    ids = {s.id for s in remaining}
    assert recent_finished.id in ids
    assert old_active.id in ids
    assert old_finished.id not in ids


def test_cleanup_tracking_sessions_preserves_active(db_session, app):
    """Active sessions (time_finished IS NULL) are never deleted regardless of age."""
    from skylines.commands.cleanup import cleanup_tracking_sessions

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["TRACKING_RETENTION_HOURS"] = 48

    john = users.john()
    add_fixtures(db_session, john)

    # Very old but still active
    ancient_active = TrackingSession(
        pilot_id=john.id,
        time_created=utcnow - timedelta(days=30),
        time_finished=None,
    )
    add_fixtures(db_session, ancient_active)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_tracking_sessions()

    assert count == 0
    assert db_session.query(TrackingSession).count() == 1


# ---------------------------------------------------------------------------
# cleanup unverified-accounts
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("files_folder")
def test_cleanup_unverified_accounts_removes_disk_files(db_session, app):
    """Bulk delete removes the users' physical IGC files from disk."""
    import os

    from skylines.commands.cleanup import cleanup_unverified_accounts
    from skylines.lib import files
    from skylines.model import IGCFile
    from tests.data import igcs

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = 168

    with open(igcs.simple_path, "rb") as f:
        filename = files.add_file("simple.igc", f)
    assert os.path.isfile(files.filename_to_path(filename))

    # unverified account past the TTL (7 days) -> deleted with its files
    john = users.john(created=utcnow - timedelta(days=8), email_verified=False)
    add_fixtures(db_session, john)
    add_fixtures(db_session, igcs.simple(owner=john, filename=filename))

    # verified account of the same age -> preserved
    jane = users.jane(created=utcnow - timedelta(days=8), email_verified=True)
    add_fixtures(db_session, jane)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_unverified_accounts()

    assert count == 1
    assert db_session.query(User).filter_by(id=john.id).first() is None
    assert db_session.query(User).filter_by(id=jane.id).first() is not None
    assert db_session.query(IGCFile).count() == 0
    assert not os.path.isfile(files.filename_to_path(filename))


def test_cleanup_unverified_accounts_skips_club_owners(db_session, app):
    """Users who own clubs are not deleted (User.delete() would refuse)."""
    from skylines.commands.cleanup import cleanup_unverified_accounts
    from skylines.model import Club

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["UNVERIFIED_ACCOUNT_TTL_HOURS"] = 168

    john = users.john(created=utcnow - timedelta(days=8), email_verified=False)
    add_fixtures(db_session, john)
    add_fixtures(db_session, Club(name="Test Club", owner_id=john.id))

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_unverified_accounts()

    assert count == 0
    assert db_session.query(User).filter_by(id=john.id).first() is not None


# ---------------------------------------------------------------------------
# cleanup user-ips
# ---------------------------------------------------------------------------


def test_cleanup_user_ips_nulls_old_ips(db_session, app):
    """IPs past retention are nulled, recent ones preserved, rows kept."""
    from skylines.commands.cleanup import cleanup_user_ips

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["USER_IP_RETENTION_DAYS"] = 90

    old = utcnow - timedelta(days=91)
    recent = utcnow - timedelta(days=30)

    john = users.john(
        created=old, created_ip="10.0.0.1", login_time=old, login_ip="10.0.0.2"
    )
    jane = users.jane(
        created=recent,
        created_ip="10.0.0.3",
        login_time=recent,
        login_ip="10.0.0.4",
    )
    add_fixtures(db_session, john, jane)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_user_ips()

    assert count == 2

    john = db_session.query(User).filter_by(id=john.id).populate_existing().first()
    jane = db_session.query(User).filter_by(id=jane.id).populate_existing().first()

    assert john.created_ip is None
    assert john.login_ip is None
    # column-nulling only: the row and its timestamps are untouched
    assert john.created == old
    assert john.login_time == old

    assert jane.created_ip == "10.0.0.3"
    assert jane.login_ip == "10.0.0.4"


def test_cleanup_user_ips_nulls_login_ip_when_login_time_is_null(db_session, app):
    """With login_time IS NULL, created is the age check for login_ip."""
    from skylines.commands.cleanup import cleanup_user_ips

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["USER_IP_RETENTION_DAYS"] = 90

    old = utcnow - timedelta(days=365)
    recent = utcnow - timedelta(days=30)

    # old account, never logged in -> login_ip cleared via created fallback
    john = users.john(
        created=old, created_ip=None, login_time=None, login_ip="10.0.0.9"
    )
    # recent account, never logged in -> login_ip kept
    jane = users.jane(
        created=recent, created_ip=None, login_time=None, login_ip="10.0.0.10"
    )
    add_fixtures(db_session, john, jane)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_user_ips()

    assert count == 1

    john = db_session.query(User).filter_by(id=john.id).populate_existing().first()
    jane = db_session.query(User).filter_by(id=jane.id).populate_existing().first()
    assert john.created_ip is None
    assert john.login_ip is None
    assert jane.login_ip == "10.0.0.10"


def test_user_ip_retention_rejects_invalid(app):
    """user_ip_retention() raises ValueError for days < 1, defaults to 90."""
    from skylines.commands.cleanup import user_ip_retention

    with app.app_context():
        app.config["USER_IP_RETENTION_DAYS"] = 0
        with pytest.raises(ValueError):
            user_ip_retention()

        app.config["USER_IP_RETENTION_DAYS"] = -1
        with pytest.raises(ValueError):
            user_ip_retention()

        app.config["USER_IP_RETENTION_DAYS"] = 90
        assert user_ip_retention() == timedelta(days=90)

        app.config.pop("USER_IP_RETENTION_DAYS")
        assert user_ip_retention() == timedelta(days=90)


# ---------------------------------------------------------------------------
# cleanup all
# ---------------------------------------------------------------------------


def test_cleanup_all_runs_everything(db_session, app):
    """cleanup all runs tokens + recovery-keys + tracking-sessions + user-ips."""
    from skylines.commands.cleanup import (
        cleanup_tokens,
        cleanup_recovery_keys,
        cleanup_tracking_sessions,
        cleanup_user_ips,
    )

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["RECOVERY_KEY_TTL_HOURS"] = 24
    app.config["TRACKING_RETENTION_HOURS"] = 48
    app.config["USER_IP_RETENTION_DAYS"] = 90

    john = users.john()
    john.recover_key = "abc123"
    john.recover_time = utcnow - timedelta(hours=48)
    john.created = utcnow - timedelta(days=100)
    john.created_ip = "10.1.1.1"
    john.login_time = utcnow - timedelta(days=100)
    john.login_ip = "10.1.1.2"
    add_fixtures(db_session, john)

    expired_token = RefreshToken(
        user_id=john.id,
        refresh_token="expired",
        expires_at=utcnow - timedelta(days=1),
    )
    old_session = TrackingSession(
        pilot_id=john.id,
        time_created=utcnow - timedelta(hours=72),
        time_finished=utcnow - timedelta(hours=71),
    )
    add_fixtures(db_session, expired_token, old_session)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            tokens = cleanup_tokens()
            recovery = cleanup_recovery_keys()
            sessions = cleanup_tracking_sessions()
            ips = cleanup_user_ips()

    assert tokens == 1
    assert recovery == 1
    assert sessions == 1
    assert ips == 2

    john = db_session.query(User).filter_by(id=john.id).populate_existing().first()
    assert john.recover_key is None
    assert john.created_ip is None
    assert john.login_ip is None
    assert db_session.query(RefreshToken).count() == 0
    assert db_session.query(TrackingSession).count() == 0


# ---------------------------------------------------------------------------
# cleanup activity-feed
# ---------------------------------------------------------------------------


def test_cleanup_activity_feed_deletes_old_events(db_session, app):
    """Events older than retention are deleted, recent ones preserved."""
    from skylines.commands.cleanup import cleanup_activity_feed
    from skylines.model import Event, Notification

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["ACTIVITY_FEED_RETENTION_DAYS"] = 90

    john = users.john()
    add_fixtures(db_session, john)

    # Old event (should be deleted)
    old_event = Event(type=Event.Type.FLIGHT, actor_id=john.id)
    old_event.time = utcnow - timedelta(days=91)

    # Recent event (should be preserved)
    recent_event = Event(type=Event.Type.FLIGHT, actor_id=john.id)
    recent_event.time = utcnow - timedelta(days=30)

    # Event exactly at boundary (should be preserved — strict <)
    boundary_event = Event(type=Event.Type.FLIGHT, actor_id=john.id)
    boundary_event.time = utcnow - timedelta(days=90)

    add_fixtures(db_session, old_event, recent_event, boundary_event)

    # Add notifications to old and recent events
    old_notif = Notification(event_id=old_event.id, recipient_id=john.id)
    recent_notif = Notification(event_id=recent_event.id, recipient_id=john.id)
    add_fixtures(db_session, old_notif, recent_notif)

    old_event_id = old_event.id
    recent_event_id = recent_event.id
    boundary_event_id = boundary_event.id

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_activity_feed()

    assert count == 1  # Only the old event

    # Verify events
    assert db_session.query(Event).filter_by(id=old_event_id).first() is None
    assert db_session.query(Event).filter_by(id=recent_event_id).first() is not None
    assert db_session.query(Event).filter_by(id=boundary_event_id).first() is not None

    # Verify notifications cascaded
    assert (
        db_session.query(Notification).filter_by(event_id=old_event_id).first() is None
    )
    assert (
        db_session.query(Notification).filter_by(event_id=recent_event_id).first()
        is not None
    )


def test_cleanup_activity_feed_at_midnight(db_session, app):
    """Rolling UTC cutoff works correctly at midnight."""
    from skylines.commands.cleanup import cleanup_activity_feed
    from skylines.model import Event

    # Just past midnight UTC
    utcnow = datetime(2026, 12, 16, 0, 0, 5)
    app.config["ACTIVITY_FEED_RETENTION_DAYS"] = 90

    john = users.john()
    add_fixtures(db_session, john)

    # Event from 90 days + 1 hour ago (should be deleted)
    old_event = Event(type=Event.Type.FLIGHT, actor_id=john.id)
    old_event.time = utcnow - timedelta(days=90, hours=1)

    # Event from 89 days 23 hours ago (should be preserved)
    recent_event = Event(type=Event.Type.FLIGHT, actor_id=john.id)
    recent_event.time = utcnow - timedelta(days=89, hours=23)

    add_fixtures(db_session, old_event, recent_event)
    old_id = old_event.id
    recent_id = recent_event.id

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_activity_feed()

    assert count == 1
    assert db_session.query(Event).filter_by(id=old_id).first() is None
    assert db_session.query(Event).filter_by(id=recent_id).first() is not None


def test_cleanup_activity_feed_preserves_flight_comments(db_session, app):
    """Flight comments are never deleted by activity-feed cleanup.

    The cleanup only deletes from the events table. Flight comments
    have their own deletion rules and are not affected.
    """
    from skylines.commands.cleanup import cleanup_activity_feed
    from skylines.model import Event, FlightComment

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["ACTIVITY_FEED_RETENTION_DAYS"] = 90

    john = users.john()
    add_fixtures(db_session, john)

    # Create old event (should be deleted)
    old_event = Event(type=Event.Type.FLIGHT_COMMENT, actor_id=john.id)
    old_event.time = utcnow - timedelta(days=100)
    add_fixtures(db_session, old_event)

    with patch("skylines.commands.cleanup.datetime") as dt_mock:
        dt_mock.utcnow.return_value = utcnow
        with app.app_context():
            count = cleanup_activity_feed()

    assert count == 1  # Old event deleted

    # Verify no flight comments were touched
    assert db_session.query(FlightComment).count() == 0


def test_activity_feed_retention_rejects_invalid(app):
    """activity_feed_retention() raises ValueError for days < 1."""
    from skylines.commands.cleanup import activity_feed_retention

    with app.app_context():
        app.config["ACTIVITY_FEED_RETENTION_DAYS"] = 0
        with pytest.raises(ValueError):
            activity_feed_retention()

        app.config["ACTIVITY_FEED_RETENTION_DAYS"] = -1
        with pytest.raises(ValueError):
            activity_feed_retention()

        app.config["ACTIVITY_FEED_RETENTION_DAYS"] = 90
        assert activity_feed_retention() == timedelta(days=90)
