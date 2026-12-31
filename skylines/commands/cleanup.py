import logging
from datetime import datetime, timedelta

import click
from flask import current_app

from skylines.database import db
from skylines.model import RefreshToken, TrackingSession, User

log = logging.getLogger(__name__)

DEFAULT_RECOVERY_KEY_TTL_HOURS = 24


def recovery_key_ttl():
    hours = current_app.config.get(
        "RECOVERY_KEY_TTL_HOURS", DEFAULT_RECOVERY_KEY_TTL_HOURS
    )
    if hours < 1:
        raise ValueError("RECOVERY_KEY_TTL_HOURS must be >= 1, got {}".format(hours))
    return timedelta(hours=hours)


def tracking_retention():
    hours = current_app.config.get("TRACKING_RETENTION_HOURS", 48)
    if hours < 1:
        raise ValueError("TRACKING_RETENTION_HOURS must be >= 1, got {}".format(hours))
    return timedelta(hours=hours)


def cleanup_tokens():
    """Delete expired OAuth refresh tokens."""
    now = datetime.utcnow()
    count = (
        db.session.query(RefreshToken)
        .filter(RefreshToken.expires_at < now)
        .delete(synchronize_session=False)
    )
    db.session.commit()
    return count


def cleanup_recovery_keys():
    """Clear expired password recovery keys."""
    cutoff = datetime.utcnow() - recovery_key_ttl()
    count = (
        db.session.query(User)
        .filter(User.recover_key.isnot(None), User.recover_time < cutoff)
        .update(
            {
                User.recover_key: None,
                User.recover_time: None,
                User.recover_ip: None,
            },
            synchronize_session=False,
        )
    )
    db.session.commit()
    return count


def cleanup_tracking_sessions():
    """Delete finished tracking sessions past retention.

    Active sessions (time_finished IS NULL) are never touched.
    """
    cutoff = datetime.utcnow() - tracking_retention()
    count = (
        db.session.query(TrackingSession)
        .filter(
            TrackingSession.time_finished.isnot(None),
            TrackingSession.time_created < cutoff,
        )
        .delete(synchronize_session=False)
    )
    db.session.commit()
    return count


@click.group(help="TTL-based cleanup of expired tokens, keys and sessions")
def manager():
    pass


@manager.command("tokens")
def tokens_command():
    """Delete expired OAuth refresh tokens."""
    count = cleanup_tokens()
    click.echo("{} expired refresh tokens deleted.".format(count))


@manager.command("recovery-keys")
def recovery_keys_command():
    """Clear expired password recovery keys."""
    count = cleanup_recovery_keys()
    click.echo("{} expired recovery keys cleared.".format(count))


@manager.command("tracking-sessions")
def tracking_sessions_command():
    """Delete finished tracking sessions past retention."""
    count = cleanup_tracking_sessions()
    click.echo("{} old tracking sessions deleted.".format(count))


@manager.command("all")
def all_command():
    """Run all cleanup tasks."""
    tokens = cleanup_tokens()
    click.echo("{} expired refresh tokens deleted.".format(tokens))
    recovery = cleanup_recovery_keys()
    click.echo("{} expired recovery keys cleared.".format(recovery))
    sessions = cleanup_tracking_sessions()
    click.echo("{} old tracking sessions deleted.".format(sessions))
